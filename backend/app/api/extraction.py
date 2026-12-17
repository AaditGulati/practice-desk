"""Extraction inspector endpoints."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app.api.presenters import normalized_bbox
from app.auth.deps import CurrentUser, DbSession
from app.models.document import Document
from app.models.extraction import (
    ExtractedField,
    ExtractionWarning,
    Page,
    TableExtraction,
    TableRow,
)
from app.schemas.extraction import (
    ExtractionExport,
    ExtractionSummary,
    FieldOut,
    PageOut,
    TableOut,
    TableRowOut,
    WarningOut,
)
from app.services import authz
from app.services import storage as storage_service

router = APIRouter(prefix="/api/documents", tags=["extraction"])

LINE_ITEM_RE = re.compile(r"^line_item_(\d+)$")
INTERNAL_FIELDS = {"reconciliation"}
WARNING_SEVERITY = {
    "reconciliation_mismatch": "error",
    "ocr_failed": "error",
    "gstin_invalid_format": "warning",
    "gstin_normalized": "warning",
    "uncertain_ocr": "warning",
    "line_item_arithmetic": "warning",
    "ambiguous_vendor": "warning",
    "total_not_found": "info",
}


def _load_doc(db, document_id: str, user):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    return doc


def _field_out(db, doc: Document, f: ExtractedField) -> FieldOut:
    meta = f.source_metadata or {}
    page = meta.get("page")
    value = f.value_text if f.value_text is not None else (str(f.value_numeric) if f.value_numeric is not None else None)
    method = meta.get("method")
    if meta.get("normalized"):
        method = f"{method} (verify)"
    return FieldOut(
        id=f.id,
        name=f.name,
        value_text=f.value_text,
        value_numeric=f.value_numeric,
        page_id=f.page_id,
        source_metadata=meta,
        value=value,
        page=page,
        bbox=normalized_bbox(db, doc.id, page, meta.get("bbox")),
        confidence=0.5 if meta.get("confidence") == "low" else None,
        source=method,
    )


def _split_fields(db, doc: Document) -> Tuple[List[FieldOut], List[Dict[str, Any]], Dict[str, Any] | None, str | None]:
    rows = db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc.id)).all()
    fields: List[FieldOut] = []
    items: List[Tuple[int, Dict[str, Any]]] = []
    reconciliation = None
    document_type = None
    for f in rows:
        m = LINE_ITEM_RE.match(f.name)
        meta = f.source_metadata or {}
        if m:
            items.append(
                (
                    int(m.group(1)),
                    {
                        "line": int(m.group(1)),
                        "page": meta.get("page"),
                        "code": meta.get("code"),
                        "description": f.value_text,
                        "quantity": meta.get("quantity"),
                        "uom": meta.get("uom"),
                        "unit_price": meta.get("unit_price"),
                        "tax_rate": meta.get("tax_rate"),
                        "amount": str(f.value_numeric) if f.value_numeric is not None else None,
                        "arithmetic_ok": meta.get("arithmetic_ok"),
                        "method": meta.get("method"),
                        "bbox": normalized_bbox(db, doc.id, meta.get("page"), meta.get("bbox")),
                    },
                )
            )
            continue
        if f.name == "reconciliation":
            reconciliation = meta
            continue
        if f.name == "document_type":
            document_type = f.value_text
        fields.append(_field_out(db, doc, f))
    items.sort(key=lambda t: t[0])
    return fields, [i for _, i in items], reconciliation, document_type


def _warning_out(w: ExtractionWarning) -> WarningOut:
    return WarningOut(
        id=w.id,
        page_number=w.page_number,
        code=w.code,
        message=w.message,
        details=w.details,
        page=w.page_number,
        severity=WARNING_SEVERITY.get(w.code, "warning"),
    )


def _table_outs(db, document_id: str) -> List[TableOut]:
    tables = db.scalars(
        select(TableExtraction)
        .where(TableExtraction.document_id == document_id)
        .order_by(TableExtraction.page_number, TableExtraction.table_index)
    ).all()
    out = []
    for t in tables:
        rows = db.scalars(select(TableRow).where(TableRow.table_id == t.id).order_by(TableRow.row_index)).all()
        out.append(
            TableOut(
                id=t.id,
                page_number=t.page_number,
                table_index=t.table_index,
                headers=t.headers,
                bbox=t.bbox,
                rows=[TableRowOut.model_validate(r) for r in rows],
            )
        )
    return out


def _transcription(db, document_id: str) -> List[Dict[str, Any]]:
    pages = db.scalars(select(Page).where(Page.document_id == document_id).order_by(Page.page_number)).all()
    return [
        {"page": p.page_number, "text": p.text_content or "", "method": p.extraction_method, "rotation": p.rotation}
        for p in pages
    ]


def _inspector_tables(line_items: List[Dict[str, Any]], tables: List[TableOut]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if line_items:
        out.append(
            {
                "name": "Invoice line items (parsed)",
                "page": None,
                "headers": ["#", "Page", "Code", "Description", "Qty", "UOM", "Unit price", "Tax %", "Amount", "Qty x rate"],
                "rows": [
                    [
                        li["line"],
                        li["page"],
                        li["code"],
                        li["description"],
                        li["quantity"],
                        li["uom"],
                        li["unit_price"],
                        li["tax_rate"],
                        li["amount"],
                        {True: "ok", False: "mismatch"}.get(li["arithmetic_ok"], "n/a"),
                    ]
                    for li in line_items
                ],
            }
        )
    for t in tables:
        out.append(
            {
                "name": f"Page {t.page_number} · table {t.table_index + 1}",
                "page": t.page_number,
                "headers": [str(h) for h in (t.headers or [])],
                "rows": [r.cells for r in t.rows],
            }
        )
    return out


@router.get("/{document_id}/extraction", response_model=ExtractionSummary)
def extraction_summary(document_id: str, db: DbSession, user: CurrentUser) -> ExtractionSummary:
    doc = _load_doc(db, document_id, user)
    fields, line_items, reconciliation, document_type = _split_fields(db, doc)
    warnings = db.scalars(select(ExtractionWarning).where(ExtractionWarning.document_id == document_id)).all()
    tables = _table_outs(db, document_id)
    return ExtractionSummary(
        document_id=doc.id,
        status=doc.status,
        page_count=doc.page_count,
        field_count=len(fields),
        table_count=len(tables),
        warning_count=len(warnings),
        fields=fields,
        warnings=[_warning_out(w) for w in warnings],
        document_type=document_type,
        line_items=line_items,
        tables=_inspector_tables(line_items, tables),
        transcription=_transcription(db, document_id),
        reconciliation=reconciliation,
    )


@router.get("/{document_id}/pages", response_model=list[PageOut])
def list_pages(document_id: str, db: DbSession, user: CurrentUser) -> list[PageOut]:
    _load_doc(db, document_id, user)
    pages = db.scalars(select(Page).where(Page.document_id == document_id).order_by(Page.page_number)).all()
    return [
        PageOut(
            id=p.id,
            page_number=p.page_number,
            width=float(p.width) if p.width is not None else None,
            height=float(p.height) if p.height is not None else None,
            extraction_method=p.extraction_method,
            rotation=p.rotation,
            text_preview=(p.text_content or "")[:240] if p.text_content else None,
        )
        for p in pages
    ]


@router.get("/{document_id}/fields", response_model=list[FieldOut])
def list_fields(document_id: str, db: DbSession, user: CurrentUser) -> list[FieldOut]:
    doc = _load_doc(db, document_id, user)
    return _split_fields(db, doc)[0]


@router.get("/{document_id}/tables", response_model=list[TableOut])
def list_tables(document_id: str, db: DbSession, user: CurrentUser) -> list[TableOut]:
    _load_doc(db, document_id, user)
    return _table_outs(db, document_id)


@router.get("/{document_id}/warnings", response_model=list[WarningOut])
def list_warnings(document_id: str, db: DbSession, user: CurrentUser) -> list[WarningOut]:
    _load_doc(db, document_id, user)
    warnings = db.scalars(select(ExtractionWarning).where(ExtractionWarning.document_id == document_id)).all()
    return [_warning_out(w) for w in warnings]


@router.get("/{document_id}/export", response_model=ExtractionExport)
def export_json(document_id: str, db: DbSession, user: CurrentUser) -> ExtractionExport:
    doc = _load_doc(db, document_id, user)
    fields, line_items, reconciliation, document_type = _split_fields(db, doc)
    warnings = db.scalars(select(ExtractionWarning).where(ExtractionWarning.document_id == document_id)).all()
    return ExtractionExport(
        document_id=doc.id,
        original_filename=doc.original_filename,
        status=doc.status,
        pages=list_pages(document_id, db, user),
        fields=fields,
        tables=_table_outs(db, document_id),
        warnings=[_warning_out(w) for w in warnings],
        exported_at=datetime.now(timezone.utc),
        document_type=document_type,
        line_items=line_items,
        transcription=_transcription(db, document_id),
        reconciliation=reconciliation,
    )


@router.get("/{document_id}/pages/{page_number}/preview")
def page_preview(document_id: str, page_number: int, db: DbSession, user: CurrentUser):
    _load_doc(db, document_id, user)
    page = db.scalar(select(Page).where(Page.document_id == document_id, Page.page_number == page_number))
    if not page or not page.preview_storage_key:
        raise HTTPException(status_code=404, detail="Preview not available")
    try:
        data = storage_service.read_bytes(page.preview_storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Preview file missing") from None
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
