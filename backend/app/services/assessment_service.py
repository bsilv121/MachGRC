"""Framework selection, control provisioning and per-requirement assessment."""

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.assessment import OrgFramework, RequirementAssessment
from app.models.control import Control
from app.models.control_framework_mapping import ControlFrameworkMapping
from app.models.control_template import ControlTemplate
from app.models.control_template_framework_mapping import ControlTemplateFrameworkMapping
from app.models.document import Document, DocumentMapping
from app.models.evidence import Evidence
from app.models.framework import Framework
from app.models.framework_domain import FrameworkDomain
from app.models.framework_requirement import FrameworkRequirement
from app.models.user import User

ASSESSMENT_STATUSES = ("not_assessed", "met", "partially_met", "not_met", "not_applicable")
POLICY_KINDS = {"policy", "procedure"}


# --------------------------------------------------------------------------------------
# Framework catalog / selection
# --------------------------------------------------------------------------------------

async def list_framework_catalog(db: AsyncSession, org_id: UUID) -> list[dict]:
    frameworks = (
        await db.execute(select(Framework).where(Framework.is_active.is_(True)).order_by(Framework.name))
    ).scalars().all()
    selected = {
        row.framework_id: row
        for row in (await db.execute(select(OrgFramework).where(OrgFramework.org_id == org_id))).scalars().all()
    }

    req_counts = dict(
        (await db.execute(
            select(FrameworkDomain.framework_id, func.count(FrameworkRequirement.id))
            .join(FrameworkRequirement, FrameworkRequirement.domain_id == FrameworkDomain.id)
            .group_by(FrameworkDomain.framework_id)
        )).all()
    )
    assessed_counts = dict(
        (await db.execute(
            select(RequirementAssessment.framework_id, func.count())
            .where(RequirementAssessment.org_id == org_id, RequirementAssessment.status != "not_assessed")
            .group_by(RequirementAssessment.framework_id)
        )).all()
    )
    confirmed_reqs = dict(
        (await db.execute(
            select(DocumentMapping.framework_id, func.count(func.distinct(DocumentMapping.requirement_id)))
            .where(DocumentMapping.org_id == org_id, DocumentMapping.status == "confirmed")
            .group_by(DocumentMapping.framework_id)
        )).all()
    )

    return [
        {
            "id": fw.id,
            "name": fw.name,
            "version": fw.version,
            "category": fw.category,
            "description": fw.description,
            "requirement_count": req_counts.get(fw.id, 0),
            "selected": fw.id in selected,
            "selected_at": selected[fw.id].created_at if fw.id in selected else None,
            "assessed_count": assessed_counts.get(fw.id, 0),
            "requirements_with_evidence": confirmed_reqs.get(fw.id, 0),
        }
        for fw in frameworks
    ]


async def get_framework(db: AsyncSession, framework_id: UUID) -> Framework:
    framework = (await db.execute(select(Framework).where(Framework.id == framework_id))).scalar_one_or_none()
    if not framework:
        raise NotFoundError(f"Framework {framework_id} not found")
    return framework


async def selected_framework_ids(db: AsyncSession, org_id: UUID) -> list[UUID]:
    rows = await db.execute(select(OrgFramework.framework_id).where(OrgFramework.org_id == org_id))
    return list(rows.scalars().all())


async def require_selected(db: AsyncSession, org_id: UUID, framework_id: UUID) -> Framework:
    framework = await get_framework(db, framework_id)
    if framework_id not in await selected_framework_ids(db, org_id):
        raise BadRequestError(f"{framework.name} has not been selected for this organization")
    return framework


async def load_requirements(db: AsyncSession, framework_id: UUID) -> list[tuple[FrameworkRequirement, FrameworkDomain]]:
    rows = await db.execute(
        select(FrameworkRequirement, FrameworkDomain)
        .join(FrameworkDomain, FrameworkRequirement.domain_id == FrameworkDomain.id)
        .where(FrameworkDomain.framework_id == framework_id)
        .order_by(FrameworkDomain.sort_order, FrameworkRequirement.sort_order)
    )
    return [(r, d) for r, d in rows.all()]


async def select_framework(
    db: AsyncSession, org_id: UUID, user: User, framework_id: UUID, provision_controls: bool = True
) -> dict:
    framework = await get_framework(db, framework_id)
    existing = (
        await db.execute(
            select(OrgFramework).where(OrgFramework.org_id == org_id, OrgFramework.framework_id == framework_id)
        )
    ).scalar_one_or_none()
    if not existing:
        db.add(OrgFramework(org_id=org_id, framework_id=framework_id, selected_by_id=user.id))
        await db.flush()

    created = 0
    if provision_controls:
        created = await provision_controls_for_framework(db, org_id, framework)
    await db.commit()
    return {"framework_id": framework_id, "selected": True, "controls_created": created}


async def unselect_framework(db: AsyncSession, org_id: UUID, framework_id: UUID) -> dict:
    existing = (
        await db.execute(
            select(OrgFramework).where(OrgFramework.org_id == org_id, OrgFramework.framework_id == framework_id)
        )
    ).scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
    return {"framework_id": framework_id, "selected": False, "controls_created": 0}


# --------------------------------------------------------------------------------------
# Control provisioning
# --------------------------------------------------------------------------------------

async def provision_controls_for_framework(db: AsyncSession, org_id: UUID, framework: Framework) -> int:
    """Create one control per requirement that has no control mapped yet (idempotent)."""
    requirements = await load_requirements(db, framework.id)

    mapped = set(
        (await db.execute(
            select(ControlFrameworkMapping.requirement_id)
            .join(Control, Control.id == ControlFrameworkMapping.control_id)
            .where(Control.org_id == org_id, ControlFrameworkMapping.framework_id == framework.id)
        )).scalars().all()
    )
    template_by_code: dict[str, ControlTemplate] = {}
    tmpl_rows = await db.execute(
        select(ControlTemplateFrameworkMapping.requirement_code, ControlTemplate)
        .join(ControlTemplate, ControlTemplate.id == ControlTemplateFrameworkMapping.control_template_id)
        .where(ControlTemplateFrameworkMapping.framework_id == framework.id)
    )
    for code, tmpl in tmpl_rows.all():
        template_by_code.setdefault(code, tmpl)

    created = 0
    for req, _domain in requirements:
        if req.id in mapped:
            continue
        control = _new_control(org_id, framework, req, template_by_code.get(req.code))
        db.add(control)
        await db.flush()
        db.add(ControlFrameworkMapping(control_id=control.id, framework_id=framework.id, requirement_id=req.id))
        created += 1
    return created


def _new_control(org_id: UUID, framework: Framework, req: FrameworkRequirement, template: ControlTemplate | None) -> Control:
    return Control(
        org_id=org_id,
        template_id=template.id if template else None,
        title=f"{req.code} — {req.title}"[:500],
        description=req.description,
        implementation_details=template.implementation_guidance if template else None,
        test_procedure=template.test_procedure if template else None,
        status="draft",
        automation_level=template.automation_level if template else "manual",
    )


async def ensure_control(db: AsyncSession, org_id: UUID, requirement_id: UUID) -> Control:
    """Return a control for the requirement, creating one when none exists."""
    row = (
        await db.execute(
            select(Control)
            .join(ControlFrameworkMapping, ControlFrameworkMapping.control_id == Control.id)
            .where(Control.org_id == org_id, ControlFrameworkMapping.requirement_id == requirement_id)
            .order_by(Control.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if row:
        return row

    req, domain = (
        await db.execute(
            select(FrameworkRequirement, FrameworkDomain)
            .join(FrameworkDomain, FrameworkDomain.id == FrameworkRequirement.domain_id)
            .where(FrameworkRequirement.id == requirement_id)
        )
    ).one()
    framework = await get_framework(db, domain.framework_id)
    control = _new_control(org_id, framework, req, None)
    db.add(control)
    await db.flush()
    db.add(ControlFrameworkMapping(control_id=control.id, framework_id=framework.id, requirement_id=req.id))
    await db.flush()
    return control


# --------------------------------------------------------------------------------------
# Assessment view
# --------------------------------------------------------------------------------------

def suggest_status(confirmed_kinds: set[str], control_implemented: bool, has_any_unconfirmed: bool = False) -> str | None:
    """Evidence-based suggestion. It is only ever a suggestion until a person accepts it."""
    has_documented = bool(confirmed_kinds & POLICY_KINDS)
    has_artifact = bool(confirmed_kinds - POLICY_KINDS)
    if (has_documented and has_artifact) or (control_implemented and (has_documented or has_artifact)):
        return "met"
    if confirmed_kinds or control_implemented:
        return "partially_met"
    return None


async def build_assessment_rows(
    db: AsyncSession, org_id: UUID, framework_id: UUID, include_suggestions: bool = False
) -> list[dict]:
    requirements = await load_requirements(db, framework_id)

    assessments = {
        a.requirement_id: a
        for a in (await db.execute(
            select(RequirementAssessment).where(
                RequirementAssessment.org_id == org_id, RequirementAssessment.framework_id == framework_id
            )
        )).scalars().all()
    }

    mapping_rows = (await db.execute(
        select(DocumentMapping, Document)
        .join(Document, Document.id == DocumentMapping.document_id)
        .where(
            DocumentMapping.org_id == org_id,
            DocumentMapping.framework_id == framework_id,
            DocumentMapping.status != "rejected",
        )
        .order_by(DocumentMapping.score.desc())
    )).all()
    docs_by_req: dict[UUID, list[tuple[DocumentMapping, Document]]] = {}
    for mapping, doc in mapping_rows:
        docs_by_req.setdefault(mapping.requirement_id, []).append((mapping, doc))

    control_rows = (await db.execute(
        select(Control, ControlFrameworkMapping.requirement_id)
        .join(ControlFrameworkMapping, ControlFrameworkMapping.control_id == Control.id)
        .where(Control.org_id == org_id, ControlFrameworkMapping.framework_id == framework_id)
    )).all()
    controls_by_req: dict[UUID, list[Control]] = {}
    for control, req_id in control_rows:
        controls_by_req.setdefault(req_id, []).append(control)

    evidence_counts: dict[UUID, int] = dict(
        (await db.execute(
            select(Evidence.control_id, func.count())
            .where(Evidence.org_id == org_id, Evidence.status == "collected")
            .group_by(Evidence.control_id)
        )).all()
    )

    rows: list[dict] = []
    for req, domain in requirements:
        assessment = assessments.get(req.id)
        stored_status = assessment.status if assessment else "not_assessed"
        pairs = docs_by_req.get(req.id, [])
        confirmed = [(m, d) for m, d in pairs if m.status == "confirmed"]
        suggested = [(m, d) for m, d in pairs if m.status == "suggested"]
        controls = controls_by_req.get(req.id, [])
        control_impl = any(c.status == "implemented" for c in controls)

        suggestion = suggest_status({d.doc_type for _m, d in confirmed}, control_impl)
        if stored_status != "not_assessed":
            effective, source = stored_status, "assessed"
        elif include_suggestions and suggestion:
            effective, source = suggestion, "suggested"
        else:
            effective, source = "not_assessed", "unassessed"

        def _doc(m: DocumentMapping, d: Document) -> dict:
            return {
                "mapping_id": m.id, "document_id": d.id, "title": d.title, "doc_type": d.doc_type,
                "filename": d.filename, "score": m.score, "confidence": m.confidence,
                "status": m.status,
                "excerpt": (m.excerpts[0]["text"] if m.excerpts else None),
                "page": (m.excerpts[0].get("page") if m.excerpts else None),
            }

        rows.append({
            "requirement_id": req.id,
            "code": req.code,
            "title": req.title,
            "description": req.description,
            "domain_code": domain.code,
            "domain_name": domain.name,
            "point_value": req.point_value,
            "meta": req.meta or {},
            "status": stored_status,
            "effective_status": effective,
            "status_source": source,
            "suggested_status": suggestion,
            "implementation_statement": assessment.implementation_statement if assessment else None,
            "responsible_role": assessment.responsible_role if assessment else None,
            "notes": assessment.notes if assessment else None,
            "assessed_at": assessment.assessed_at if assessment else None,
            "confirmed_documents": [_doc(m, d) for m, d in confirmed],
            "suggested_documents": [_doc(m, d) for m, d in suggested],
            "controls": [{"id": c.id, "title": c.title, "status": c.status} for c in controls],
            "evidence_count": sum(evidence_counts.get(c.id, 0) for c in controls),
        })
    return rows


async def set_assessment(
    db: AsyncSession, org_id: UUID, user: User, framework_id: UUID, requirement_id: UUID, data: dict,
    source: str = "manual",
) -> RequirementAssessment:
    req_row = (
        await db.execute(
            select(FrameworkRequirement.id)
            .join(FrameworkDomain, FrameworkDomain.id == FrameworkRequirement.domain_id)
            .where(FrameworkRequirement.id == requirement_id, FrameworkDomain.framework_id == framework_id)
        )
    ).scalar_one_or_none()
    if req_row is None:
        raise NotFoundError("Requirement not found in this framework")

    status = data.get("status")
    if status is not None and status not in ASSESSMENT_STATUSES:
        raise BadRequestError(f"status must be one of {', '.join(ASSESSMENT_STATUSES)}")

    assessment = (
        await db.execute(
            select(RequirementAssessment).where(
                RequirementAssessment.org_id == org_id, RequirementAssessment.requirement_id == requirement_id
            )
        )
    ).scalar_one_or_none()
    if assessment is None:
        assessment = RequirementAssessment(
            org_id=org_id, framework_id=framework_id, requirement_id=requirement_id, status="not_assessed"
        )
        db.add(assessment)

    for key in ("status", "implementation_statement", "responsible_role", "notes"):
        if key in data and data[key] is not None:
            setattr(assessment, key, data[key])
    assessment.source = source
    assessment.assessed_by_id = user.id
    assessment.assessed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assessment)
    return assessment


async def accept_suggestions(
    db: AsyncSession, org_id: UUID, user: User, framework_id: UUID, statuses: tuple[str, ...] = ("met", "partially_met")
) -> int:
    rows = await build_assessment_rows(db, org_id, framework_id, include_suggestions=False)
    accepted = 0
    for row in rows:
        if row["status"] == "not_assessed" and row["suggested_status"] in statuses:
            await set_assessment(
                db, org_id, user, framework_id, row["requirement_id"],
                {"status": row["suggested_status"]}, source="accepted_suggestion",
            )
            accepted += 1
    return accepted


def default_assessment_date() -> date:
    return date.today()
