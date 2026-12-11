from uuid import UUID

from fastapi import APIRouter, Query

from app.core.audit_middleware import log_audit
from app.core.dependencies import DB, AnyInternalUser, ComplianceUser, VerifiedOrgId
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.compliance import (
    ManualMappingCreate,
    MappingBulkReview,
    MappingResponse,
    MappingReview,
)
from app.services import document_service

router = APIRouter(prefix="/organizations/{org_id}/mappings", tags=["mappings"])


@router.get("", response_model=PaginatedResponse)
async def list_mappings(
    org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser,
    status: str | None = None, document_id: UUID | None = None, framework_id: UUID | None = None,
    requirement_id: UUID | None = None, min_score: float | None = Query(None, ge=0, le=1),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
):
    items, total = await document_service.list_mappings(
        db, org_id, status=status, document_id=document_id, framework_id=framework_id,
        requirement_id=requirement_id, min_score=min_score, page=page, page_size=page_size,
    )
    return PaginatedResponse(
        items=[MappingResponse(**i) for i in items],
        total=total, page=page, page_size=page_size, total_pages=(total + page_size - 1) // page_size,
    )


@router.post("", response_model=MappingResponse, status_code=201)
async def create_manual_mapping(org_id: VerifiedOrgId, data: ManualMappingCreate, db: DB, current_user: ComplianceUser):
    mapping = await document_service.create_manual_mapping(
        db, org_id, current_user, data.document_id, data.requirement_id, data.control_id, data.note
    )
    await log_audit(db, current_user, "map", "document_mapping", str(mapping.id), org_id)
    items, _ = await document_service.list_mappings(db, org_id, document_id=data.document_id, page=1, page_size=1000)
    return next(i for i in items if i["id"] == mapping.id)


@router.post("/bulk", response_model=MessageResponse)
async def bulk_review(org_id: VerifiedOrgId, data: MappingBulkReview, db: DB, current_user: ComplianceUser):
    count = await document_service.bulk_review(
        db, org_id, current_user, data.action, mapping_ids=data.mapping_ids, min_score=data.min_score,
        document_id=data.document_id, framework_id=data.framework_id,
    )
    await log_audit(db, current_user, f"bulk_{data.action}", "document_mapping", f"{count} mappings", org_id)
    return MessageResponse(message=f"{count} mapping(s) {'confirmed' if data.action == 'confirm' else 'rejected'}")


@router.patch("/{mapping_id}", response_model=MappingResponse)
async def review_mapping(
    org_id: VerifiedOrgId, mapping_id: UUID, data: MappingReview, db: DB, current_user: ComplianceUser
):
    mapping = await document_service.review_mapping(db, org_id, current_user, mapping_id, data.action, data.control_id)
    await log_audit(db, current_user, data.action, "document_mapping", str(mapping_id), org_id)
    items, _ = await document_service.list_mappings(db, org_id, document_id=mapping.document_id, page=1, page_size=1000)
    return next(i for i in items if i["id"] == mapping.id)
