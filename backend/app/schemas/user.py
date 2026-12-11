from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

# super_admin is a platform role and is intentionally not assignable through the API.
AssignableRole = Literal[
    "admin",
    "compliance_manager",
    "control_owner",
    "employee",
    "executive",
    "auditor_internal",
    "auditor_external",
]


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    role: AssignableRole = "employee"
    department: str | None = None


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: AssignableRole | None = None
    department: str | None = None
    is_active: bool | None = None


class UserResponse(BaseModel):
    id: UUID
    org_id: UUID
    keycloak_id: str
    email: str
    full_name: str
    role: str
    department: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserCreatedResponse(UserResponse):
    temporary_password: str | None = None
