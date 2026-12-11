import logging
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.database import async_session
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_token
from app.models.organization import Organization
from app.models.user import User

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Role constants
# ---------------------------------------------------------------------------
SUPER_ADMIN = "super_admin"  # platform operator: can see and manage every tenant
ADMIN = "admin"  # tenant administrator: limited to their own organization
COMPLIANCE_MANAGER = "compliance_manager"
CONTROL_OWNER = "control_owner"
EMPLOYEE = "employee"
EXECUTIVE = "executive"
AUDITOR_INTERNAL = "auditor_internal"
AUDITOR_EXTERNAL = "auditor_external"

ALL_ROLES = (
    SUPER_ADMIN,
    ADMIN,
    COMPLIANCE_MANAGER,
    CONTROL_OWNER,
    EMPLOYEE,
    EXECUTIVE,
    AUDITOR_INTERNAL,
    AUDITOR_EXTERNAL,
)

# Roles a tenant admin is allowed to hand out. super_admin is never assignable through the API.
ASSIGNABLE_ROLES = tuple(r for r in ALL_ROLES if r != SUPER_ADMIN)

INTERNAL_ROLES = (
    SUPER_ADMIN,
    ADMIN,
    COMPLIANCE_MANAGER,
    CONTROL_OWNER,
    EMPLOYEE,
    EXECUTIVE,
    AUDITOR_INTERNAL,
)

DEV_ORG_SLUG = "machgrc-demo"
DEV_KEYCLOAK_ID = "dev-bypass-admin"


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


async def _get_or_create_dev_user(db: AsyncSession) -> User:
    result = await db.execute(select(User).where(User.keycloak_id == DEV_KEYCLOAK_ID))
    user = result.scalar_one_or_none()
    if user:
        return user

    org = (
        await db.execute(select(Organization).where(Organization.slug == DEV_ORG_SLUG))
    ).scalar_one_or_none()
    if org is None:
        org = Organization(name="MachGRC Demo Org", slug=DEV_ORG_SLUG, industry="Defense Contracting")
        db.add(org)
        await db.flush()

    user = User(
        org_id=org.id,
        keycloak_id=DEV_KEYCLOAK_ID,
        email="dev@machgrc.local",
        full_name="Dev Administrator",
        role=SUPER_ADMIN,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db),
) -> User:
    settings = get_settings()

    if not authorization or not authorization.startswith("Bearer "):
        if settings.dev_auth_bypass_active:
            return await _get_or_create_dev_user(db)
        raise UnauthorizedError("Missing or invalid authorization header")

    token = authorization.split(" ", 1)[1]
    payload = await decode_token(token)

    keycloak_id = payload.get("sub")
    if not keycloak_id:
        raise UnauthorizedError("Invalid token payload")

    result = await db.execute(select(User).where(User.keycloak_id == keycloak_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise NotFoundError(
            "No MachGRC account is linked to this identity. Ask your administrator to create your user."
        )

    if not user.is_active:
        raise ForbiddenError("User account is deactivated")

    return user


async def verify_org_access(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
) -> UUID:
    """Verify the authenticated user belongs to the requested organization.

    Platform super admins can access any organization. Everyone else must belong
    to the organization in the URL path.
    """
    if current_user.role == SUPER_ADMIN:
        return org_id
    if str(current_user.org_id) != str(org_id):
        raise ForbiddenError("Access denied: you do not belong to this organization")
    return org_id


# Type aliases for dependency injection
DB = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


class RoleChecker:
    """FastAPI dependency that enforces role-based access control.

    ``super_admin`` always passes.
    """

    def __init__(self, *allowed_roles: str) -> None:
        self.allowed_roles: set[str] = set(allowed_roles)

    async def __call__(
        self,
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role == SUPER_ADMIN:
            return current_user

        if current_user.role not in self.allowed_roles:
            raise ForbiddenError(
                f"Role '{current_user.role}' does not have access. "
                f"Required: {', '.join(sorted(self.allowed_roles)) or SUPER_ADMIN}"
            )
        return current_user


# Platform-level: only the platform operator (cross-tenant operations)
PlatformAdmin = Annotated[User, Depends(RoleChecker())]
# Tenant-level admin (and platform operator)
AdminUser = Annotated[User, Depends(RoleChecker(ADMIN))]
ComplianceUser = Annotated[User, Depends(RoleChecker(ADMIN, COMPLIANCE_MANAGER))]
# May upload documents / evidence and update controls they own
ContributorUser = Annotated[
    User, Depends(RoleChecker(ADMIN, COMPLIANCE_MANAGER, CONTROL_OWNER))
]
AnyInternalUser = Annotated[User, Depends(RoleChecker(*INTERNAL_ROLES))]

# Org-scoped access — validates the org_id path param against the user's org
VerifiedOrgId = Annotated[UUID, Depends(verify_org_access)]
