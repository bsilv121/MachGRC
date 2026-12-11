from uuid import UUID

from fastapi import APIRouter

from app.core.audit_middleware import log_audit
from app.core.dependencies import DB, AnyInternalUser, ComplianceUser, VerifiedOrgId
from app.schemas.common import MessageResponse
from app.schemas.compliance import (
    AssessmentUpdate,
    FrameworkCatalogItem,
    FrameworkSelection,
    FrameworkSelectionResult,
    PoamItemUpdate,
    SystemProfileData,
)
from app.services import assessment_service, deliverable_service, document_service, poam_service, scoring_service

router = APIRouter(prefix="/organizations/{org_id}/compliance", tags=["compliance"])


@router.get("/overview")
async def overview(org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser):
    catalog = await assessment_service.list_framework_catalog(db, org_id)
    frameworks = []
    for fw in catalog:
        if not fw["selected"]:
            continue
        score = await scoring_service.score_framework(db, org_id, fw["id"])
        frameworks.append({
            "id": fw["id"], "name": fw["name"], "version": fw["version"], "method": score["method"],
            "score_pct": score["score_pct"], "rating": score["rating"], "counts": score["counts"],
            "total_requirements": score["total_requirements"], "assessed_pct": score["assessed_pct"],
            "requirements_with_evidence": fw["requirements_with_evidence"],
            "sprs": score["sprs"]["score"] if "sprs" in score else None,
            "level2_status": score["sprs"]["level2_status"] if "sprs" in score else None,
            "level1_met": score["level1"]["all_met"] if "level1" in score else None,
        })
    return {
        "frameworks": frameworks,
        "available_frameworks": len(catalog),
        "documents": await document_service.document_stats(db, org_id),
    }


@router.get("/frameworks", response_model=list[FrameworkCatalogItem])
async def list_frameworks(org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser):
    return await assessment_service.list_framework_catalog(db, org_id)


@router.put("/frameworks/{framework_id}", response_model=FrameworkSelectionResult)
async def set_framework_selection(
    org_id: VerifiedOrgId, framework_id: UUID, data: FrameworkSelection, db: DB, current_user: ComplianceUser
):
    if data.selected:
        result = await assessment_service.select_framework(
            db, org_id, current_user, framework_id, data.provision_controls
        )
    else:
        result = await assessment_service.unselect_framework(db, org_id, framework_id)
    await log_audit(db, current_user, "select" if data.selected else "unselect", "framework", str(framework_id), org_id)
    return result


@router.get("/frameworks/{framework_id}/assessment")
async def get_assessment(
    org_id: VerifiedOrgId, framework_id: UUID, db: DB, current_user: AnyInternalUser,
    include_suggestions: bool = False,
):
    framework = await assessment_service.require_selected(db, org_id, framework_id)
    rows = await assessment_service.build_assessment_rows(db, org_id, framework_id, include_suggestions)
    score = scoring_service.compute_score(framework, rows, include_suggestions)

    domains: dict[str, dict] = {}
    for row in rows:
        domain = domains.setdefault(row["domain_code"], {"code": row["domain_code"], "name": row["domain_name"], "requirements": []})
        domain["requirements"].append(row)
    return {
        "framework": {"id": framework.id, "name": framework.name, "version": framework.version, "category": framework.category},
        "score": score,
        "domains": list(domains.values()),
    }


@router.put("/frameworks/{framework_id}/requirements/{requirement_id}")
async def update_requirement_assessment(
    org_id: VerifiedOrgId, framework_id: UUID, requirement_id: UUID, data: AssessmentUpdate,
    db: DB, current_user: ComplianceUser,
):
    await assessment_service.require_selected(db, org_id, framework_id)
    assessment = await assessment_service.set_assessment(
        db, org_id, current_user, framework_id, requirement_id, data.model_dump(exclude_unset=True)
    )
    await log_audit(db, current_user, "assess", "requirement", str(requirement_id), org_id,
                    changes=data.model_dump(exclude_unset=True))
    return {"requirement_id": assessment.requirement_id, "status": assessment.status,
            "implementation_statement": assessment.implementation_statement,
            "responsible_role": assessment.responsible_role, "notes": assessment.notes,
            "assessed_at": assessment.assessed_at}


@router.post("/frameworks/{framework_id}/accept-suggestions", response_model=MessageResponse)
async def accept_suggestions(org_id: VerifiedOrgId, framework_id: UUID, db: DB, current_user: ComplianceUser):
    await assessment_service.require_selected(db, org_id, framework_id)
    accepted = await assessment_service.accept_suggestions(db, org_id, current_user, framework_id)
    await log_audit(db, current_user, "accept_suggestions", "framework", str(framework_id), org_id)
    return MessageResponse(message=f"Accepted {accepted} evidence-based suggestion(s)")


@router.get("/frameworks/{framework_id}/score")
async def get_score(
    org_id: VerifiedOrgId, framework_id: UUID, db: DB, current_user: AnyInternalUser,
    include_suggestions: bool = False,
):
    return await scoring_service.score_framework(db, org_id, framework_id, include_suggestions)


# ---- POA&M ------------------------------------------------------------------------------------

@router.get("/frameworks/{framework_id}/poam")
async def get_poam(
    org_id: VerifiedOrgId, framework_id: UUID, db: DB, current_user: ComplianceUser,
    include_suggestions: bool = False, include_unassessed: bool = False,
):
    items = await poam_service.sync_poam(db, org_id, framework_id, include_suggestions, include_unassessed)
    return {"framework_id": framework_id, "items": items}


@router.patch("/poam/{item_id}")
async def update_poam_item(
    org_id: VerifiedOrgId, item_id: UUID, data: PoamItemUpdate, db: DB, current_user: ComplianceUser
):
    payload = data.model_dump(exclude_unset=True)
    if "milestones" in payload and payload["milestones"] is not None:
        payload["milestones"] = [m if isinstance(m, dict) else m.model_dump() for m in payload["milestones"]]
    item = await poam_service.update_item(db, org_id, item_id, payload)
    await log_audit(db, current_user, "update", "poam_item", str(item_id), org_id)
    return {"id": item.id, "status": item.status}


# ---- System profile -------------------------------------------------------------------------------

@router.get("/system-profile", response_model=SystemProfileData)
async def get_system_profile(org_id: VerifiedOrgId, db: DB, current_user: AnyInternalUser):
    profile = await deliverable_service.get_profile(db, org_id)
    return SystemProfileData.model_validate(profile) if profile else SystemProfileData()


@router.put("/system-profile", response_model=SystemProfileData)
async def put_system_profile(org_id: VerifiedOrgId, data: SystemProfileData, db: DB, current_user: ComplianceUser):
    profile = await deliverable_service.upsert_profile(db, org_id, data.model_dump(exclude_unset=True))
    await log_audit(db, current_user, "update", "system_profile", str(profile.id), org_id)
    return SystemProfileData.model_validate(profile)
