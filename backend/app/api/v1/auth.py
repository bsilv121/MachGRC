from fastapi import APIRouter
from sqlalchemy import select

from app.config import get_settings
from app.core.dependencies import DB, CurrentUser
from app.models.organization import Organization
from app.schemas.auth import UserInfo

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=UserInfo)
async def get_me(current_user: CurrentUser, db: DB):
    org = (
        await db.execute(select(Organization).where(Organization.id == current_user.org_id))
    ).scalar_one_or_none()
    return UserInfo(
        keycloak_id=current_user.keycloak_id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        org_id=str(current_user.org_id),
        org_name=org.name if org else None,
        dev_mode=get_settings().dev_auth_bypass_active,
    )


@router.post("/logout")
async def logout():
    return {"message": "Logged out successfully. Clear tokens on client side."}
