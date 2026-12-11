from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.core.audit_middleware import log_audit
from app.core.dependencies import DB, AnyInternalUser, ComplianceUser, ContributorUser, VerifiedOrgId
from app.core.exceptions import BadRequestError
from app.core.tasks import spawn
from app.models.document import Document
from app.schemas.common import PaginatedResponse
from app.schemas.compliance import (
    DocumentDetailResponse,
    DocumentResponse,
    DocumentUpdate,
    MappingResponse,
    ReprocessRequest,
)
from app.services import document_service

router = APIRouter(prefix="/organizations/{org_id}/documents", tags=["documents"])


def _counts(doc: Document) -> dict:
    counts = {"suggested": 0, "confirmed": 0, "rejected": 0}
    for m in doc.mappings or []:
        counts[m.status] = counts.get(m.status, 0) + 1
    return counts


def serialize_document(doc: Document, detail: bool = False) -> dict:
    data = {
        "id": doc.id, "org_id": doc.org_id, "title": doc.title, "filename": doc.filename,
        "content_type": doc.content_type, "file_ext": doc.file_ext, "size_bytes": doc.size_bytes,
        "sha256": doc.sha256, "doc_type": doc.doc_type, "doc_type_source": doc.doc_type_source,
        "status": doc.status, "extraction_method": doc.extraction_method,
        "extraction_error": doc.extraction_error, "page_count": doc.page_count, "word_count": doc.word_count,
        "summary": doc.summary, "keywords": doc.keywords or [], "framework_ids": doc.framework_ids or [],
        "processed_at": doc.processed_at, "created_at": doc.created_at, "updated_at": doc.updated_at,
        "mapping_counts": _counts(doc),
    }
    if detail:
        data["processing_log"] = doc.processing_log or []
    return data


@router.get("/stats")
async def stats(org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser):
    return await document_service.document_stats(db, org_id)


@router.get("", response_model=PaginatedResponse)
async def list_documents(
    org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser,
    status: str | None = None, doc_type: str | None = None, search: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
):
    docs, total = await document_service.list_documents(db, org_id, status, doc_type, search, page, page_size)
    return PaginatedResponse(
        items=[DocumentResponse(**serialize_document(d)) for d in docs],
        total=total, page=page, page_size=page_size, total_pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=DocumentDetailResponse, status_code=201)
async def upload_document(
    org_id: VerifiedOrgId, db: DB, current_user: ContributorUser,
    file: UploadFile = File(...),
    doc_type: str | None = Form(None),
    title: str | None = Form(None),
    framework_ids: str | None = Form(None, description="Comma-separated framework ids to map against"),
    wait: bool = Query(False, description="Process synchronously instead of in the background"),
):
    max_bytes = get_settings().MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)

    ids: list[UUID] | None = None
    if framework_ids:
        try:
            ids = [UUID(part.strip()) for part in framework_ids.split(",") if part.strip()]
        except ValueError as exc:
            raise BadRequestError("framework_ids must be a comma-separated list of UUIDs") from exc

    doc = await document_service.create_document(
        db, org_id, current_user, file.filename or "upload", data, doc_type or None, title or None, ids
    )
    await log_audit(db, current_user, "import", "document", str(doc.id), org_id)

    if wait:
        doc = await document_service.process_document(db, org_id, doc.id)
        await db.refresh(doc)
    else:
        spawn(document_service.process_document_background(doc.id, org_id))
    return DocumentDetailResponse(**serialize_document(doc, detail=True))


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: AnyInternalUser):
    doc = await document_service.get_document(db, org_id, document_id)
    return DocumentDetailResponse(**serialize_document(doc, detail=True))


@router.get("/{document_id}/text")
async def get_document_text(org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: AnyInternalUser):
    doc = await document_service.get_document(db, org_id, document_id)
    pages = (doc.text_content or "").split("\f") if doc.file_ext != ".docx" else [doc.text_content or ""]
    return {
        "document_id": doc.id, "method": doc.extraction_method, "word_count": doc.word_count,
        "pages": [{"page": (i + 1) if doc.file_ext != ".docx" else None, "text": t} for i, t in enumerate(pages) if t.strip()],
    }


@router.get("/{document_id}/mappings", response_model=list[MappingResponse])
async def get_document_mappings(org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: AnyInternalUser):
    await document_service.get_document(db, org_id, document_id)
    items, _ = await document_service.list_mappings(db, org_id, document_id=document_id, page=1, page_size=100)
    return items


@router.get("/{document_id}/download")
async def download_document(
    org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: AnyInternalUser,
    inline: bool = False,
):
    doc = await document_service.get_document(db, org_id, document_id)
    data = await document_service.read_document_bytes(doc)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{doc.filename}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
        },
    )


@router.patch("/{document_id}", response_model=DocumentDetailResponse)
async def update_document(
    org_id: VerifiedOrgId, document_id: UUID, data: DocumentUpdate, db: DB, current_user: ComplianceUser
):
    doc = await document_service.get_document(db, org_id, document_id)
    if data.title is not None:
        doc.title = data.title
    if data.doc_type is not None:
        doc.doc_type, doc.doc_type_source = data.doc_type, "user"
    await db.commit()
    await db.refresh(doc)
    return DocumentDetailResponse(**serialize_document(doc, detail=True))


@router.post("/{document_id}/reprocess", response_model=DocumentDetailResponse)
async def reprocess_document(
    org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: ContributorUser,
    data: ReprocessRequest | None = None, wait: bool = False,
):
    doc = await document_service.get_document(db, org_id, document_id)
    if data and data.framework_ids is not None:
        doc.framework_ids = [str(f) for f in data.framework_ids]
        await db.commit()
    if wait:
        doc = await document_service.process_document(db, org_id, document_id)
    else:
        doc.status = "processing"
        await db.commit()
        spawn(document_service.process_document_background(document_id, org_id))
    await db.refresh(doc)
    return DocumentDetailResponse(**serialize_document(doc, detail=True))


@router.delete("/{document_id}", status_code=204)
async def delete_document(org_id: VerifiedOrgId, document_id: UUID, db: DB, current_user: ComplianceUser):
    await document_service.delete_document(db, org_id, document_id)
    await log_audit(db, current_user, "delete", "document", str(document_id), org_id)
