import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel, GUID, JSONType


class Document(BaseModel):
    """An imported policy, procedure, evidence file or other supporting document."""

    __tablename__ = "documents"

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(150), nullable=False)
    file_ext: Mapped[str] = mapped_column(String(10), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(1000), nullable=False)

    # policy | procedure | evidence | other
    doc_type: Mapped[str] = mapped_column(String(30), default="other")
    doc_type_source: Mapped[str] = mapped_column(String(20), default="auto")  # auto | user

    # uploaded | processing | processed | needs_ocr | failed
    status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    # pdf_text | docx | ocr | image_ocr | none
    extraction_method: Mapped[str | None] = mapped_column(String(30))
    extraction_error: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    word_count: Mapped[int | None] = mapped_column(Integer)
    text_content: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list | None] = mapped_column(JSONType(), default=list)

    # Frameworks this document is analysed against (ids)
    framework_ids: Mapped[list | None] = mapped_column(JSONType(), default=list)
    processing_log: Mapped[list | None] = mapped_column(JSONType(), default=list)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id"))

    mappings = relationship(
        "DocumentMapping", back_populates="document", cascade="all, delete-orphan", lazy="selectin"
    )


class DocumentMapping(BaseModel):
    """A suggested/confirmed link between a document and a framework requirement (and control)."""

    __tablename__ = "document_mappings"

    org_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("documents.id"), nullable=False, index=True
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("frameworks.id"), nullable=False
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("framework_requirements.id"), nullable=False, index=True
    )
    control_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("controls.id"))
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("evidence.id"))

    score: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[str] = mapped_column(String(20), default="low")  # high | medium | low
    method: Mapped[str] = mapped_column(String(30), default="lexical")  # lexical | citation | llm | manual
    rationale: Mapped[str | None] = mapped_column(Text)
    excerpts: Mapped[list | None] = mapped_column(JSONType(), default=list)  # [{page, text}]

    # suggested | confirmed | rejected
    status: Mapped[str] = mapped_column(String(20), default="suggested", index=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document = relationship("Document", back_populates="mappings")
    framework = relationship("Framework")
    requirement = relationship("FrameworkRequirement")
    control = relationship("Control")
