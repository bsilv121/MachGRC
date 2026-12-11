import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel, GUID, JSONType


class OrgFramework(BaseModel):
    """A framework an organization has selected to be evaluated against."""

    __tablename__ = "org_frameworks"
    __table_args__ = (UniqueConstraint("org_id", "framework_id", name="uq_org_framework"),)

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, index=True
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("frameworks.id"), nullable=False
    )
    selected_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id"))
    assessment_date: Mapped[date | None] = mapped_column(Date)

    framework = relationship("Framework", lazy="selectin")


class RequirementAssessment(BaseModel):
    """The organization's assessed implementation status for one framework requirement."""

    __tablename__ = "requirement_assessments"
    __table_args__ = (
        UniqueConstraint("org_id", "requirement_id", name="uq_assessment_org_requirement"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, index=True
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("frameworks.id"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("framework_requirements.id"), nullable=False
    )
    # not_assessed | met | partially_met | not_met | not_applicable
    status: Mapped[str] = mapped_column(String(30), default="not_assessed")
    implementation_statement: Mapped[str | None] = mapped_column(Text)
    responsible_role: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    # manual | accepted_suggestion
    source: Mapped[str] = mapped_column(String(30), default="manual")
    assessed_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id"))
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PoamItem(BaseModel):
    """Plan of Action & Milestones entry for a requirement that is not fully met."""

    __tablename__ = "poam_items"
    __table_args__ = (UniqueConstraint("org_id", "requirement_id", name="uq_poam_org_requirement"),)

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, index=True
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("frameworks.id"), nullable=False, index=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("framework_requirements.id"), nullable=False
    )
    item_number: Mapped[int] = mapped_column(Integer, default=0)
    weakness: Mapped[str | None] = mapped_column(Text)
    point_value: Mapped[int | None] = mapped_column(Integer)
    responsible_party: Mapped[str | None] = mapped_column(String(255))
    resources_required: Mapped[str | None] = mapped_column(Text)
    scheduled_completion: Mapped[date | None] = mapped_column(Date)
    milestones: Mapped[list | None] = mapped_column(JSONType(), default=list)  # [{description, due_date, done}]
    status: Mapped[str] = mapped_column(String(30), default="open")  # open | in_progress | closed | risk_accepted
    comments: Mapped[str | None] = mapped_column(Text)
    identified_by: Mapped[str | None] = mapped_column(String(255))
    auto_generated: Mapped[bool] = mapped_column(Boolean, default=True)

    requirement = relationship("FrameworkRequirement")


class SystemProfile(BaseModel):
    """System identification and boundary information used to build the SSP."""

    __tablename__ = "system_profiles"

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, unique=True
    )
    system_name: Mapped[str | None] = mapped_column(String(255))
    system_abbreviation: Mapped[str | None] = mapped_column(String(50))
    system_description: Mapped[str | None] = mapped_column(Text)
    operating_status: Mapped[str | None] = mapped_column(String(50))  # operational | under_development | major_modification
    data_types: Mapped[str | None] = mapped_column(Text)  # e.g. CUI (CTI, Export Controlled), FCI, ePHI, CHD
    categorization: Mapped[str | None] = mapped_column(String(100))
    system_owner: Mapped[str | None] = mapped_column(String(255))
    security_officer: Mapped[str | None] = mapped_column(String(255))
    authorizing_official: Mapped[str | None] = mapped_column(String(255))
    boundary_description: Mapped[str | None] = mapped_column(Text)
    environment_description: Mapped[str | None] = mapped_column(Text)
    network_architecture: Mapped[str | None] = mapped_column(Text)
    interconnections: Mapped[list | None] = mapped_column(JSONType(), default=list)  # [{name, type, description}]
    roles: Mapped[list | None] = mapped_column(JSONType(), default=list)  # [{role, name, responsibilities}]
    cage_code: Mapped[str | None] = mapped_column(String(20))
    duns_uei: Mapped[str | None] = mapped_column(String(30))
