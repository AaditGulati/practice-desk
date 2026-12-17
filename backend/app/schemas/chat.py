"""Chat and citation schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChatSessionCreate(BaseModel):
    firm_id: str
    client_workspace_id: str
    title: Optional[str] = None
    document_filter: Optional[List[str]] = None


class ChatSessionOut(BaseModel):
    id: str
    firm_id: str
    client_workspace_id: str
    title: Optional[str] = None
    document_filter: Optional[List[Any]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CitationOut(BaseModel):
    id: str
    chunk_id: str
    document_id: str
    page_number: Optional[int] = None
    bbox: Optional[Dict[str, Any]] = None
    quote: Optional[str] = None
    content: Optional[str] = None
    original_filename: Optional[str] = None
    # Viewer-friendly aliases; bbox above is normalized (0-1) with the raw box under bbox.source
    page: Optional[int] = None
    passage: Optional[str] = None
    document_filename: Optional[str] = None
    page_image_url: Optional[str] = None

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    meta: Optional[Dict[str, Any]] = None
    created_at: datetime
    citations: List[CitationOut] = []

    model_config = {"from_attributes": True}


class ChatMessageCreate(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class CitationDetailOut(BaseModel):
    id: str
    chunk_id: str
    document_id: str
    page_number: Optional[int] = None
    bbox: Optional[Dict[str, Any]] = None
    quote: Optional[str] = None
    content: str
    parent_section: Optional[str] = None
    original_filename: str
    firm_id: str
    client_workspace_id: str
    page: Optional[int] = None
    passage: Optional[str] = None
    document_filename: Optional[str] = None
    page_image_url: Optional[str] = None
