from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.core.audit_middleware import log_audit
from app.core.dependencies import DB, AnyInternalUser, ComplianceUser, VerifiedOrgId
from app.schemas.common import PaginatedResponse
from app.schemas.compliance import DeliverableCreate
from app.schemas.report import ReportResponse
from app.services import deliverable_service

router = APIRouter(prefix="/organizations/{org_id}/deliverables", tags=["deliverables"])


@router.get("/kinds")
async def kinds(org_id: VerifiedOrgId, current_user: AnyInternalUser):
    return [{"kind": k, "label": v["label"], "formats": list(v["formats"])} for k, v in deliverable_service.KINDS.items()]


@router.get("", response_model=PaginatedResponse)
async def list_deliverables(
    org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser, kind: str | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
):
    items, total = await deliverable_service.list_deliverables(db, org_id, kind, page, page_size)
    return PaginatedResponse(
        items=[ReportResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size, total_pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=ReportResponse, status_code=201)
async def generate_deliverable(org_id: VerifiedOrgId, data: DeliverableCreate, db: DB, current_user: ComplianceUser):
    report = await deliverable_service.generate(
        db, org_id, current_user, data.kind, data.framework_id, data.format,
        include_suggestions=data.include_suggestions, include_unassessed=data.include_unassessed,
    )
    await log_audit(db, current_user, f"generate_{data.kind}", "report", str(report.id), org_id)
    return report


@router.get("/{report_id}/download")
async def download_deliverable(org_id: VerifiedOrgId, report_id: UUID, db: DB, current_user: AnyInternalUser):
    data, filename, media_type = await deliverable_service.read_deliverable(db, org_id, report_id)
    return Response(
        content=data, media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{report_id}", status_code=204)
async def delete_deliverable(org_id: VerifiedOrgId, report_id: UUID, db: DB, current_user: ComplianceUser):
    await deliverable_service.delete_deliverable(db, org_id, report_id)
