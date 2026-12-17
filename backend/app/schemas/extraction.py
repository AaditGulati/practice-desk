"""Extraction response schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class PageOut(BaseModel):
    id: str
    page_number: int
    width: Optional[float] = None
    height: Optional[float] = None
    extraction_method: Optional[str] = None
    rotation: int = 0
    text_preview: Optional[str] = None

    model_config = {"from_attributes": True}


class FieldOut(BaseModel):
    id: str
    name: str
    value_text: Optional[str] = None
    value_numeric: Optional[Decimal] = None
    page_id: Optional[str] = None
    source_metadata: Optional[Dict[str, Any]] = None
    # Inspector conveniences derived from the stored values
    value: Optional[str] = None
    page: Optional[int] = None
    bbox: Optional[Dict[str, Any]] = None
    confidence: Optional[float] = None
    source: Optional[str] = None

    model_config = {"from_attributes": True}


class TableRowOut(BaseModel):
    id: str
    row_index: int
    cells: List[Any]

    model_config = {"from_attributes": True}


class TableOut(BaseModel):
    id: str
    page_number: int
    table_index: int
    headers: Optional[List[Any]] = None
    bbox: Optional[Dict[str, Any]] = None
    rows: List[TableRowOut] = []

    model_config = {"from_attributes": True}


class WarningOut(BaseModel):
    id: str
    page_number: Optional[int] = None
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    page: Optional[int] = None
    severity: str = "warning"

    model_config = {"from_attributes": True}


class ExtractionSummary(BaseModel):
    document_id: str
    status: str
    page_count: Optional[int] = None
    field_count: int
    table_count: int
    warning_count: int
    fields: List[FieldOut] = []
    warnings: List[WarningOut] = []
    document_type: Optional[str] = None
    line_items: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    transcription: List[Dict[str, Any]] = []
    reconciliation: Optional[Dict[str, Any]] = None


class ExtractionExport(BaseModel):
    document_id: str
    original_filename: str
    status: str
    pages: List[PageOut]
    fields: List[FieldOut]
    tables: List[TableOut]
    warnings: List[WarningOut]
    exported_at: datetime
    document_type: Optional[str] = None
    line_items: List[Dict[str, Any]] = []
    transcription: List[Dict[str, Any]] = []
    reconciliation: Optional[Dict[str, Any]] = None
    coordinate_system: Dict[str, str] = {
        "origin": "top-left",
        "units": "PDF points for PDF pages; pixels for image uploads",
        "page_numbering": "1-based",
    }
