"""Document import, analysis pipeline and mapping review."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filestore
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.control import Control
from app.models.control_framework_mapping import ControlFrameworkMapping
from app.models.document import Document, DocumentMapping
from app.models.evidence import Evidence
from app.models.framework import Framework
from app.models.framework_domain import FrameworkDomain
from app.models.framework_requirement import FrameworkRequirement
from app.models.user import User
from app.services import assessment_service, document_ingest, mapping_engine

logger = logging.getLogger(__name__)

DOC_TYPES = ("policy", "procedure", "evidence", "other")
MAX_TEXT_CHARS = 2_000_000


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _log(doc: Document, message: str, level: str = "info") -> None:
    entries = list(doc.processing_log or [])
    entries.append({"ts": _now().isoformat(), "level": level, "message": message})
    doc.processing_log = entries


# --------------------------------------------------------------------------------------
# Upload
# --------------------------------------------------------------------------------------

async def create_document(
    db: AsyncSession,
    org_id: UUID,
    user: User,
    filename: str,
    data: bytes,
    doc_type: str | None = None,
    title: str | None = None,
    framework_ids: list[UUID] | None = None,
) -> Document:
    try:
        ext = document_ingest.validate_upload(filename, data)
    except document_ingest.IngestError as exc:
        raise BadRequestError(str(exc)) from exc

    if doc_type is not None and doc_type not in DOC_TYPES:
        raise BadRequestError(f"doc_type must be one of {', '.join(DOC_TYPES)}")

    digest = hashlib.sha256(data).hexdigest()
    duplicate = (
        await db.execute(select(Document).where(Document.org_id == org_id, Document.sha256 == digest))
    ).scalars().first()
    if duplicate:
        raise ConflictError(f"This file was already imported as '{duplicate.title}'")

    if framework_ids:
        known = set((await db.execute(select(Framework.id).where(Framework.id.in_(framework_ids)))).scalars().all())
        missing = [str(f) for f in framework_ids if f not in known]
        if missing:
            raise BadRequestError(f"Unknown framework id(s): {', '.join(missing)}")

    doc_id = uuid4()
    key = filestore.build_key(org_id, "documents", doc_id, filename)
    await asyncio.to_thread(filestore.save_bytes, key, data)

    safe_filename = filestore.safe_name(filename)
    doc = Document(
        id=doc_id,
        org_id=org_id,
        title=(title or document_ingest.guess_title(filename, "")).strip()[:500],
        filename=safe_filename,
        content_type=document_ingest.EXTENSION_CONTENT_TYPES[ext],
        file_ext=ext,
        size_bytes=len(data),
        sha256=digest,
        storage_key=key,
        doc_type=doc_type or "other",
        doc_type_source="user" if doc_type else "auto",
        status="uploaded",
        framework_ids=[str(f) for f in (framework_ids or [])],
        uploaded_by_id=user.id,
        processing_log=[],
        keywords=[],
    )
    _log(doc, f"Received {safe_filename} ({len(data):,} bytes, sha256 {digest[:12]}…)")
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


async def get_document(db: AsyncSession, org_id: UUID, document_id: UUID) -> Document:
    doc = (
        await db.execute(select(Document).where(Document.id == document_id, Document.org_id == org_id))
    ).scalar_one_or_none()
    if not doc:
        raise NotFoundError(f"Document {document_id} not found")
    return doc


async def list_documents(
    db: AsyncSession, org_id: UUID, status: str | None = None, doc_type: str | None = None,
    search: str | None = None, page: int = 1, page_size: int = 50,
) -> tuple[list[Document], int]:
    conditions = [Document.org_id == org_id]
    if status:
        conditions.append(Document.status == status)
    if doc_type:
        wanted = [t.strip() for t in doc_type.split(",") if t.strip()]
        conditions.append(Document.doc_type.in_(wanted))
    if search:
        like = f"%{search.lower()}%"
        conditions.append(func.lower(Document.title).like(like) | func.lower(Document.filename).like(like))

    total = (await db.execute(select(func.count()).select_from(Document).where(*conditions))).scalar() or 0
    rows = await db.execute(
        select(Document).where(*conditions).order_by(Document.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars().all()), total


async def document_stats(db: AsyncSession, org_id: UUID) -> dict:
    by_status = dict((await db.execute(
        select(Document.status, func.count()).where(Document.org_id == org_id).group_by(Document.status)
    )).all())
    by_type = dict((await db.execute(
        select(Document.doc_type, func.count()).where(Document.org_id == org_id).group_by(Document.doc_type)
    )).all())
    by_mapping = dict((await db.execute(
        select(DocumentMapping.status, func.count()).where(DocumentMapping.org_id == org_id)
        .group_by(DocumentMapping.status)
    )).all())
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "by_type": by_type,
        "mappings": {"suggested": by_mapping.get("suggested", 0), "confirmed": by_mapping.get("confirmed", 0),
                     "rejected": by_mapping.get("rejected", 0)},
    }


async def delete_document(db: AsyncSession, org_id: UUID, document_id: UUID) -> None:
    doc = await get_document(db, org_id, document_id)
    evidence_ids = [m.evidence_id for m in doc.mappings if m.evidence_id]
    key = doc.storage_key
    await db.delete(doc)  # mappings are removed by the relationship cascade
    await db.flush()
    if evidence_ids:
        await db.execute(delete(Evidence).where(Evidence.id.in_(evidence_ids), Evidence.org_id == org_id))
    await db.commit()
    await asyncio.to_thread(filestore.delete, key)


async def read_document_bytes(doc: Document) -> bytes:
    if not filestore.exists(doc.storage_key):
        raise NotFoundError("The stored file is missing")
    return await asyncio.to_thread(filestore.read_bytes, doc.storage_key)


# --------------------------------------------------------------------------------------
# Processing pipeline
# --------------------------------------------------------------------------------------

async def _requirement_refs(db: AsyncSession, framework_ids: list[UUID]) -> list[mapping_engine.RequirementRef]:
    rows = await db.execute(
        select(FrameworkRequirement, FrameworkDomain, Framework)
        .join(FrameworkDomain, FrameworkDomain.id == FrameworkRequirement.domain_id)
        .join(Framework, Framework.id == FrameworkDomain.framework_id)
        .where(Framework.id.in_(framework_ids))
    )
    return [
        mapping_engine.RequirementRef(
            id=req.id, framework_id=fw.id, framework_name=fw.name, code=req.code, title=req.title,
            description=req.description or "", domain_name=dom.name,
        )
        for req, dom, fw in rows.all()
    ]


async def process_document(db: AsyncSession, org_id: UUID, document_id: UUID) -> Document:
    """Extract text, classify, summarise and map a document. Never raises for bad input: the
    document is flagged ``failed`` / ``needs_ocr`` with an explanation instead."""
    doc = await get_document(db, org_id, document_id)
    doc.status = "processing"
    doc.extraction_error = None
    _log(doc, "Pipeline started: extract → classify → map")
    await db.commit()

    # ---- 1. extract -------------------------------------------------------------
    try:
        data = await read_document_bytes(doc)
        _log(doc, f"Extracting text from {doc.file_ext.lstrip('.').upper()}…")
        await db.commit()
        result = await asyncio.to_thread(document_ingest.extract_text, doc.file_ext, data)
        if result.needs_ocr and doc.file_ext in {".png", ".jpg", ".jpeg"}:
            vision = await document_ingest.llm_vision_text(data, doc.content_type)
            if vision:
                result.pages, result.method, result.needs_ocr = [{"page": 1, "text": vision}], "image_ocr", False
                _log(doc, "No local OCR engine; transcribed the image with the configured vision model")
    except (document_ingest.IngestError, NotFoundError) as exc:
        message = exc.detail if isinstance(exc, NotFoundError) else str(exc)
        doc.status, doc.extraction_error = "failed", message
        _log(doc, f"Extraction failed: {message}", "error")
        await db.commit()
        return doc
    except Exception as exc:  # unexpected parser failure
        logger.exception("Extraction crashed for %s", document_id)
        doc.status, doc.extraction_error = "failed", f"Unexpected error while reading the file: {exc}"
        _log(doc, doc.extraction_error, "error")
        await db.commit()
        return doc

    for warning in result.warnings:
        _log(doc, warning, "warn")

    text = result.text
    doc.extraction_method = result.method
    doc.page_count = result.page_count
    doc.word_count = len(text.split())
    doc.text_content = text[:MAX_TEXT_CHARS]

    if result.needs_ocr or not text.strip():
        doc.status = "needs_ocr" if result.needs_ocr else "failed"
        doc.extraction_error = (
            "Text could not be extracted: install Tesseract OCR (or configure a vision model) and re-process."
            if result.needs_ocr else "No extractable text was found in the file."
        )
        _log(doc, doc.extraction_error, "warn")
        await db.commit()
        return doc
    _log(doc, f"Extracted {doc.word_count:,} words via {result.method}")

    # ---- 2. classify / summarise -----------------------------------------------
    if doc.doc_type_source == "auto":
        doc.doc_type = document_ingest.classify_document(doc.filename, text, doc.file_ext)
        _log(doc, f"Classified as '{doc.doc_type}'")
    if doc.title == document_ingest.guess_title(doc.filename, ""):
        doc.title = document_ingest.guess_title(doc.filename, text)[:500]
    doc.summary = document_ingest.summarize(text)
    doc.keywords = document_ingest.extract_keywords(text)
    await db.commit()

    # ---- 3. map ------------------------------------------------------------------
    await map_document(db, org_id, doc)
    doc.status = "processed"
    doc.processed_at = _now()
    _log(doc, "Pipeline complete")
    await db.commit()
    await db.refresh(doc)
    return doc


async def map_document(db: AsyncSession, org_id: UUID, doc: Document) -> int:
    framework_ids = [UUID(f) for f in (doc.framework_ids or [])]
    if not framework_ids:
        framework_ids = await assessment_service.selected_framework_ids(db, org_id)
    if not framework_ids:
        _log(doc, "No frameworks selected for this organization — mapping skipped", "warn")
        await db.commit()
        return 0

    refs = await _requirement_refs(db, framework_ids)
    names = sorted({r.framework_name for r in refs})
    _log(doc, f"Scoring passages against {len(refs)} requirements ({', '.join(names)})")
    await db.commit()

    chunks = document_ingest.chunk_pages(_pages_from_text(doc))
    candidates = await asyncio.to_thread(mapping_engine.map_chunks_to_requirements, chunks, refs)

    by_id = {r.id: r for r in refs}
    if candidates and mapping_engine.get_settings().llm_available:
        _log(doc, "Asking the LLM to verify the strongest candidates…")
        await db.commit()
        candidates = await mapping_engine.refine_with_llm(doc.title, doc.doc_type, candidates, by_id)

    # keep human decisions; refresh the suggestions
    existing = (
        await db.execute(select(DocumentMapping).where(DocumentMapping.document_id == doc.id))
    ).scalars().all()
    decided = {m.requirement_id for m in existing if m.status in ("confirmed", "rejected")}
    for mapping in existing:
        if mapping.status == "suggested":
            await db.delete(mapping)
    await db.flush()

    created = 0
    for cand in candidates:
        if cand.requirement_id in decided:
            continue
        control = (
            await db.execute(
                select(Control.id)
                .join(ControlFrameworkMapping, ControlFrameworkMapping.control_id == Control.id)
                .where(Control.org_id == org_id, ControlFrameworkMapping.requirement_id == cand.requirement_id)
                .order_by(Control.created_at).limit(1)
            )
        ).scalar_one_or_none()
        db.add(DocumentMapping(
            org_id=org_id, document_id=doc.id, framework_id=cand.framework_id,
            requirement_id=cand.requirement_id, control_id=control, score=cand.score,
            confidence=cand.confidence, method=cand.method, rationale=cand.rationale,
            excerpts=cand.excerpts, status="suggested",
        ))
        created += 1

    per_framework: dict[str, int] = {}
    for cand in candidates:
        per_framework[by_id[cand.requirement_id].framework_name] = per_framework.get(by_id[cand.requirement_id].framework_name, 0) + 1
    detail = ", ".join(f"{n}: {c}" for n, c in sorted(per_framework.items())) or "none above threshold"
    _log(doc, f"Created {created} mapping suggestion(s) — {detail}")
    await db.commit()
    return created


def _pages_from_text(doc: Document) -> list[dict]:
    """Rebuild the page structure from stored text (pages are separated by form feeds)."""
    text = doc.text_content or ""
    if doc.file_ext == ".docx":
        return [{"page": None, "text": text}]
    return [{"page": i + 1, "text": part} for i, part in enumerate(text.split("\f"))]

async def process_document_background(document_id: UUID, org_id: UUID) -> None:
    from app.core.database import async_session

    async with async_session() as db:
        try:
            await process_document(db, org_id, document_id)
        except Exception as exc:
            logger.exception("Document processing failed")
            await db.rollback()
            doc = await get_document(db, org_id, document_id)
            doc.status, doc.extraction_error = "failed", f"Processing error: {exc}"
            await db.commit()


# --------------------------------------------------------------------------------------
# Mapping review
# --------------------------------------------------------------------------------------

async def list_mappings(
    db: AsyncSession, org_id: UUID, *, status: str | None = None, document_id: UUID | None = None,
    framework_id: UUID | None = None, requirement_id: UUID | None = None, min_score: float | None = None,
    page: int = 1, page_size: int = 50,
) -> tuple[list[dict], int]:
    conditions = [DocumentMapping.org_id == org_id]
    if status:
        conditions.append(DocumentMapping.status == status)
    if document_id:
        conditions.append(DocumentMapping.document_id == document_id)
    if framework_id:
        conditions.append(DocumentMapping.framework_id == framework_id)
    if requirement_id:
        conditions.append(DocumentMapping.requirement_id == requirement_id)
    if min_score is not None:
        conditions.append(DocumentMapping.score >= min_score)

    total = (await db.execute(select(func.count()).select_from(DocumentMapping).where(*conditions))).scalar() or 0
    rows = await db.execute(
        select(DocumentMapping, Document, FrameworkRequirement, Framework, Control)
        .join(Document, Document.id == DocumentMapping.document_id)
        .join(FrameworkRequirement, FrameworkRequirement.id == DocumentMapping.requirement_id)
        .join(Framework, Framework.id == DocumentMapping.framework_id)
        .outerjoin(Control, Control.id == DocumentMapping.control_id)
        .where(*conditions)
        .order_by(DocumentMapping.score.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    return [serialize_mapping(m, d, r, f, c) for m, d, r, f, c in rows.all()], total


def serialize_mapping(m: DocumentMapping, d: Document, r: FrameworkRequirement, f: Framework, c: Control | None) -> dict:
    return {
        "id": m.id, "document_id": m.document_id, "document_title": d.title, "document_type": d.doc_type,
        "framework_id": m.framework_id, "framework_name": f.name,
        "requirement_id": m.requirement_id, "requirement_code": r.code, "requirement_title": r.title,
        "control_id": m.control_id, "control_title": c.title if c else None,
        "score": m.score, "confidence": m.confidence, "method": m.method, "rationale": m.rationale,
        "excerpts": m.excerpts or [], "status": m.status, "evidence_id": m.evidence_id,
        "reviewed_at": m.reviewed_at, "created_at": m.created_at,
    }


async def _get_mapping(db: AsyncSession, org_id: UUID, mapping_id: UUID) -> DocumentMapping:
    mapping = (
        await db.execute(select(DocumentMapping).where(DocumentMapping.id == mapping_id, DocumentMapping.org_id == org_id))
    ).scalar_one_or_none()
    if not mapping:
        raise NotFoundError(f"Mapping {mapping_id} not found")
    return mapping


async def _create_evidence(db: AsyncSession, org_id: UUID, mapping: DocumentMapping, doc: Document) -> Evidence:
    control = None
    if mapping.control_id:
        control = (
            await db.execute(select(Control).where(Control.id == mapping.control_id, Control.org_id == org_id))
        ).scalar_one_or_none()
    if control is None:
        control = await assessment_service.ensure_control(db, org_id, mapping.requirement_id)
        mapping.control_id = control.id

    evidence = Evidence(
        org_id=org_id,
        control_id=control.id,
        title=doc.title[:500],
        status="collected",
        collected_at=_now(),
        file_url=f"documents/{doc.id}",
        file_name=doc.filename,
        artifact_hash=doc.sha256,
        data={
            "document_id": str(doc.id), "mapping_id": str(mapping.id), "doc_type": doc.doc_type,
            "excerpt": (mapping.excerpts[0]["text"] if mapping.excerpts else None),
            "score": mapping.score,
        },
        collection_method="manual",
        collector="document_import",
    )
    db.add(evidence)
    await db.flush()
    return evidence


async def review_mapping(
    db: AsyncSession, org_id: UUID, user: User, mapping_id: UUID, action: str, control_id: UUID | None = None,
) -> DocumentMapping:
    if action not in ("confirm", "reject", "reset"):
        raise BadRequestError("action must be confirm, reject or reset")
    mapping = await _get_mapping(db, org_id, mapping_id)
    doc = await get_document(db, org_id, mapping.document_id)

    if control_id:
        control = (
            await db.execute(select(Control).where(Control.id == control_id, Control.org_id == org_id))
        ).scalar_one_or_none()
        if not control:
            raise NotFoundError("Control not found")
        mapping.control_id = control.id

    if action == "confirm":
        if mapping.status != "confirmed" or not mapping.evidence_id:
            evidence = await _create_evidence(db, org_id, mapping, doc)
            mapping.evidence_id = evidence.id
        mapping.status = "confirmed"
    else:
        if mapping.evidence_id:
            await db.execute(delete(Evidence).where(Evidence.id == mapping.evidence_id, Evidence.org_id == org_id))
            mapping.evidence_id = None
        mapping.status = "rejected" if action == "reject" else "suggested"

    mapping.reviewed_by_id = user.id
    mapping.reviewed_at = _now()
    await db.commit()
    await db.refresh(mapping)
    return mapping


async def bulk_review(
    db: AsyncSession, org_id: UUID, user: User, action: str, *, mapping_ids: list[UUID] | None = None,
    min_score: float | None = None, document_id: UUID | None = None, framework_id: UUID | None = None,
) -> int:
    conditions = [DocumentMapping.org_id == org_id, DocumentMapping.status == "suggested"]
    if mapping_ids:
        conditions.append(DocumentMapping.id.in_(mapping_ids))
    if min_score is not None:
        conditions.append(DocumentMapping.score >= min_score)
    if document_id:
        conditions.append(DocumentMapping.document_id == document_id)
    if framework_id:
        conditions.append(DocumentMapping.framework_id == framework_id)
    if not (mapping_ids or min_score is not None or document_id or framework_id):
        raise BadRequestError("Provide mapping_ids, min_score, document_id or framework_id")

    ids = list((await db.execute(select(DocumentMapping.id).where(*conditions))).scalars().all())
    for mapping_id in ids:
        await review_mapping(db, org_id, user, mapping_id, action)
    return len(ids)


async def create_manual_mapping(
    db: AsyncSession, org_id: UUID, user: User, document_id: UUID, requirement_id: UUID,
    control_id: UUID | None = None, note: str | None = None,
) -> DocumentMapping:
    doc = await get_document(db, org_id, document_id)
    row = (
        await db.execute(
            select(FrameworkRequirement, FrameworkDomain)
            .join(FrameworkDomain, FrameworkDomain.id == FrameworkRequirement.domain_id)
            .where(FrameworkRequirement.id == requirement_id)
        )
    ).first()
    if not row:
        raise NotFoundError("Requirement not found")
    _req, domain = row

    existing = (
        await db.execute(
            select(DocumentMapping).where(
                DocumentMapping.document_id == doc.id, DocumentMapping.requirement_id == requirement_id
            )
        )
    ).scalar_one_or_none()
    if existing:
        return await review_mapping(db, org_id, user, existing.id, "confirm", control_id)

    mapping = DocumentMapping(
        org_id=org_id, document_id=doc.id, framework_id=domain.framework_id, requirement_id=requirement_id,
        control_id=control_id, score=1.0, confidence="high", method="manual",
        rationale=note or "Mapped manually by a reviewer.", excerpts=[], status="suggested",
    )
    db.add(mapping)
    await db.flush()
    return await review_mapping(db, org_id, user, mapping.id, "confirm", control_id)
