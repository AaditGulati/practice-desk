"""Document and job schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: str
    firm_id: str
    client_workspace_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    content_sha256: str
    status: str
    page_count: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    job_id: Optional[str] = None
    deduplicated: bool = False
    # Processing state from the latest job, flattened for list/detail views
    filename: Optional[str] = None
    stage: Optional[str] = None
    failure_stage: Optional[str] = None
    error_message: Optional[str] = None
    attempts: Optional[int] = None

    model_config = {"from_attributes": True}


class DocumentListOut(BaseModel):
    items: List[DocumentOut]
    total: int


class JobOut(BaseModel):
    id: str
    document_id: str
    status: str
    stage: Optional[str] = None
    attempt_count: int
    last_error: Optional[str] = None
    failure_stage: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UploadResult(BaseModel):
    documents: List[DocumentOut]
    errors: List[Dict[str, Any]] = Field(default_factory=list)
