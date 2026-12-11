from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

DocType = Literal["policy", "procedure", "evidence", "other"]
AssessmentStatus = Literal["not_assessed", "met", "partially_met", "not_met", "not_applicable"]


# ---- Documents / mappings ---------------------------------------------------------------

class ProcessingLogEntry(BaseModel):
    ts: str
    level: str
    message: str


class MappingCounts(BaseModel):
    suggested: int = 0
    confirmed: int = 0
    rejected: int = 0


class DocumentResponse(BaseModel):
    id: UUID
    org_id: UUID
    title: str
    filename: str
    content_type: str
    file_ext: str
    size_bytes: int
    sha256: str
    doc_type: str
    doc_type_source: str
    status: str
    extraction_method: str | None
    extraction_error: str | None
    page_count: int | None
    word_count: int | None
    summary: str | None
    keywords: list[str] = []
    framework_ids: list[str] = []
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    mapping_counts: MappingCounts = MappingCounts()


class DocumentDetailResponse(DocumentResponse):
    processing_log: list[ProcessingLogEntry] = []


class DocumentUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=500)
    doc_type: DocType | None = None


class ReprocessRequest(BaseModel):
    framework_ids: list[UUID] | None = None


class MappingResponse(BaseModel):
    id: UUID
    document_id: UUID
    document_title: str
    document_type: str
    framework_id: UUID
    framework_name: str
    requirement_id: UUID
    requirement_code: str
    requirement_title: str
    control_id: UUID | None
    control_title: str | None
    score: float
    confidence: str
    method: str
    rationale: str | None
    excerpts: list[dict] = []
    status: str
    evidence_id: UUID | None
    reviewed_at: datetime | None
    created_at: datetime


class MappingReview(BaseModel):
    action: Literal["confirm", "reject", "reset"]
    control_id: UUID | None = None


class MappingBulkReview(BaseModel):
    action: Literal["confirm", "reject"]
    mapping_ids: list[UUID] | None = None
    min_score: float | None = Field(None, ge=0, le=1)
    document_id: UUID | None = None
    framework_id: UUID | None = None


class ManualMappingCreate(BaseModel):
    document_id: UUID
    requirement_id: UUID
    control_id: UUID | None = None
    note: str | None = Field(None, max_length=1000)


# ---- Frameworks / assessment ---------------------------------------------------------------

class FrameworkCatalogItem(BaseModel):
    id: UUID
    name: str
    version: str
    category: str | None
    description: str | None
    requirement_count: int
    selected: bool
    selected_at: datetime | None
    assessed_count: int
    requirements_with_evidence: int


class FrameworkSelection(BaseModel):
    selected: bool = True
    provision_controls: bool = True


class FrameworkSelectionResult(BaseModel):
    framework_id: UUID
    selected: bool
    controls_created: int


class AssessmentUpdate(BaseModel):
    status: AssessmentStatus | None = None
    implementation_statement: str | None = Field(None, max_length=8000)
    responsible_role: str | None = Field(None, max_length=255)
    notes: str | None = Field(None, max_length=4000)


# ---- POA&M --------------------------------------------------------------------------------------

class Milestone(BaseModel):
    description: str
    due_date: str | None = None
    done: bool = False


class PoamItemUpdate(BaseModel):
    weakness: str | None = Field(None, max_length=8000)
    responsible_party: str | None = Field(None, max_length=255)
    resources_required: str | None = Field(None, max_length=4000)
    scheduled_completion: date | None = None
    milestones: list[Milestone] | None = None
    status: Literal["open", "in_progress", "closed", "risk_accepted"] | None = None
    comments: str | None = Field(None, max_length=4000)


# ---- System profile -----------------------------------------------------------------------------

class SystemProfileData(BaseModel):
    system_name: str | None = Field(None, max_length=255)
    system_abbreviation: str | None = Field(None, max_length=50)
    system_description: str | None = None
    operating_status: str | None = Field(None, max_length=50)
    data_types: str | None = None
    categorization: str | None = Field(None, max_length=100)
    system_owner: str | None = Field(None, max_length=255)
    security_officer: str | None = Field(None, max_length=255)
    authorizing_official: str | None = Field(None, max_length=255)
    boundary_description: str | None = None
    environment_description: str | None = None
    network_architecture: str | None = None
    interconnections: list[dict] | None = None
    roles: list[dict] | None = None
    cage_code: str | None = Field(None, max_length=20)
    duns_uei: str | None = Field(None, max_length=30)

    model_config = {"from_attributes": True}


# ---- Deliverables -----------------------------------------------------------------------------

class DeliverableCreate(BaseModel):
    kind: Literal["ssp", "poam", "score_report"]
    framework_id: UUID
    format: str = Field(..., min_length=2, max_length=10)
    include_suggestions: bool = False
    include_unassessed: bool = False
