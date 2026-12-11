import logging
import secrets
from uuid import UUID

import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from app.services.keycloak_service import keycloak_service

logger = logging.getLogger(__name__)


async def list_users(
    db: AsyncSession, org_id: UUID, page: int = 1, page_size: int = 50
) -> tuple[list[User], int]:
    count_q = select(func.count()).select_from(User).where(User.org_id == org_id)
    total = (await db.execute(count_q)).scalar() or 0

    q = (
        select(User)
        .where(User.org_id == org_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .order_by(User.created_at.desc())
    )
    result = await db.execute(q)
    return list(result.scalars().all()), total


async def create_user(db: AsyncSession, org_id: UUID, data: UserCreate) -> tuple[User, str]:
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise ConflictError(f"User with email '{data.email}' already exists")

    name_parts = data.full_name.split(" ", 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    temp_password = secrets.token_urlsafe(12)
    try:
        keycloak_id = await keycloak_service.create_user(
            email=data.email,
            first_name=first_name,
            last_name=last_name,
            temp_password=temp_password,
        )
    except httpx.HTTPError as exc:
        logger.error("Keycloak user creation failed: %s", exc)
        raise BadRequestError("Identity provider rejected the user creation request") from exc

    try:
        await keycloak_service.assign_realm_role(keycloak_id, data.role)
    except httpx.HTTPError as exc:
        # The authoritative role is stored in the MachGRC database; the realm role is informational.
        logger.warning("Could not assign realm role %s: %s", data.role, exc)

    user = User(
        org_id=org_id,
        keycloak_id=keycloak_id,
        email=data.email,
        full_name=data.full_name,
        role=data.role,
        department=data.department,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user, temp_password


async def get_user(db: AsyncSession, org_id: UUID, user_id: UUID) -> User:
    result = await db.execute(
        select(User).where(User.id == user_id, User.org_id == org_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise NotFoundError(f"User {user_id} not found")
    return user


async def update_user(
    db: AsyncSession, org_id: UUID, user_id: UUID, data: UserUpdate, actor: User | None = None
) -> User:
    user = await get_user(db, org_id, user_id)
    if user.role == "super_admin" and (actor is None or actor.role != "super_admin"):
        raise ForbiddenError("Platform administrators can only be modified by platform administrators")
    update_data = data.model_dump(exclude_unset=True)
    if actor is not None and actor.id == user.id and ("role" in update_data or update_data.get("is_active") is False):
        raise ForbiddenError("You cannot change your own role or deactivate yourself")
    for field, value in update_data.items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return user


async def delete_user(db: AsyncSession, org_id: UUID, user_id: UUID, actor: User | None = None) -> None:
    user = await get_user(db, org_id, user_id)
    if actor is not None and actor.id == user.id:
        raise ForbiddenError("You cannot deactivate yourself")
    if user.role == "super_admin" and (actor is None or actor.role != "super_admin"):
        raise ForbiddenError("Platform administrators can only be modified by platform administrators")
    user.is_active = False
    await db.commit()
