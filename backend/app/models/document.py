"""Document and processing job models."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, List, Optional
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.extraction import (
        ExtractedField,
        ExtractionWarning,
        Page,
        SearchableChunk,
        TableExtraction,
    )
    from app.models.firm import ClientWorkspace, Firm


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("client_workspace_id", "content_sha256", name="uq_doc_workspace_sha256"),
    )

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    firm_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("client_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    firm: Mapped["Firm"] = relationship()
    workspace: Mapped["ClientWorkspace"] = relationship(back_populates="documents")
    jobs: Mapped[List["ProcessingJob"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    pages: Mapped[List["Page"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    fields: Mapped[List["ExtractedField"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    tables: Mapped[List["TableExtraction"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    warnings: Mapped[List["ExtractionWarning"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    chunks: Mapped[List["SearchableChunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    document_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    firm_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("firms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    # queued|processing|ready|failed
    stage: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_owner: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    failure_stage: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # extraction|indexing|null
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="jobs")


class WorkspaceIndexRevision(Base):
    __tablename__ = "workspace_index_revisions"
    __table_args__ = (UniqueConstraint("client_workspace_id", name="uq_workspace_index_rev"),)

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    client_workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("client_workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class StoredFile(Base):
    """Original uploads and page previews when STORAGE_BACKEND=database."""

    __tablename__ = "stored_files"

    storage_key: Mapped[str] = mapped_column(String(512), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
