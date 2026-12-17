"""End-to-end extraction: pages, fields, tables, warnings, reconciliation."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.extraction import handwriting, invoices, native, ocr, reconcile, tables
from app.models.document import Document
from app.models.extraction import (
    ExtractedField,
    ExtractionWarning,
    Page,
    TableExtraction,
    TableRow,
)
from app.services import storage as storage_service

logger = get_logger(__name__)


@dataclass
class PipelineResult:
    page_count: int = 0
    field_count: int = 0
    table_count: int = 0
    warning_count: int = 0
    full_text: str = ""
    page_texts: Dict[int, str] = field(default_factory=dict)
    blocks_by_page: Dict[int, list] = field(default_factory=dict)
    identifier_rereads: Dict[str, List[str]] = field(default_factory=dict)


def _clear_prior_extraction(db: Session, document_id: str) -> None:
    for model in (TableRow, TableExtraction, ExtractedField, ExtractionWarning, Page):
        if model is TableRow:
            # delete via tables
            tbl_ids = [t.id for t in db.query(TableExtraction).filter_by(document_id=document_id).all()]
            if tbl_ids:
                db.query(TableRow).filter(TableRow.table_id.in_(tbl_ids)).delete(synchronize_session=False)
            continue
        db.query(model).filter_by(document_id=document_id).delete(synchronize_session=False)
    db.flush()


def _add_warning(
    db: Session,
    document_id: str,
    code: str,
    message: str,
    page_number: int | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        ExtractionWarning(
            document_id=document_id,
            page_number=page_number,
            code=code,
            message=message,
            details=details,
        )
    )


def _collect_rereads(result: PipelineResult, ocr_res) -> None:
    try:
        for token, readings in ocr.reread_labelled_identifiers(ocr_res).items():
            result.identifier_rereads.setdefault(token, []).extend(readings)
    except Exception:
        logger.warning("identifier re-read failed", exc_info=True)


def _anchor_bbox(blocks: list, *needles: Optional[str]) -> Optional[dict]:
    """Bounding box of the first block containing a needle (or its first words)."""
    normalized = [(b, " ".join(b.text.split()).lower()) for b in blocks]
    for needle in needles:
        if not needle:
            continue
        probe = " ".join(needle.split()[:4]).lower()
        if len(probe) < 3:
            continue
        for b, text in normalized:
            if probe in text:
                return b.bbox
    return None


def process_document(db: Session, document: Document) -> PipelineResult:
    path = storage_service.absolute_path(document.storage_key)
    if not path.is_file():
        raise FileNotFoundError(f"Missing storage file: {document.storage_key}")

    _clear_prior_extraction(db, document.id)
    result = PipelineResult()
    content_type = document.content_type
    parse_pages: List[tuple[int, str]] = []

    if content_type.startswith("image/"):
        result = _process_image(db, document, path, result, parse_pages)
    elif content_type == "application/pdf":
        result = _process_pdf(db, document, path, result, parse_pages)
    else:
        raise ValueError(f"Unsupported content type: {content_type}")

    parsed = invoices.parse_invoice_document(parse_pages, result.identifier_rereads)
    pages_by_number = {
        p.page_number: p for p in db.query(Page).filter_by(document_id=document.id).all()
    }

    for f in parsed.fields:
        page_no = f.source.get("page")
        bbox = _anchor_bbox(result.blocks_by_page.get(page_no, []), f.source.get("line"), f.value_text)
        source = dict(f.source)
        if bbox:
            source["bbox"] = bbox
        db.add(
            ExtractedField(
                document_id=document.id,
                page_id=pages_by_number[page_no].id if page_no in pages_by_number else None,
                name=f.name,
                value_text=f.value_text,
                value_numeric=f.value_numeric,
                source_metadata=source,
            )
        )
        result.field_count += 1

    for idx, li in enumerate(parsed.line_items):
        bbox = _anchor_bbox(
            result.blocks_by_page.get(li.page, []), li.raw.split(" | ")[0], li.code, li.description
        )
        db.add(
            ExtractedField(
                document_id=document.id,
                page_id=pages_by_number[li.page].id if li.page in pages_by_number else None,
                name=f"line_item_{idx + 1}",
                value_text=li.description or None,
                value_numeric=li.amount,
                source_metadata={
                    "page": li.page,
                    "code": li.code,
                    "quantity": str(li.quantity) if li.quantity is not None else None,
                    "uom": li.uom,
                    "unit_price": str(li.unit_price) if li.unit_price is not None else None,
                    "tax_rate": li.tax_rate,
                    "arithmetic_ok": li.arithmetic_ok,
                    "method": li.method,
                    "raw": li.raw,
                    "bbox": bbox,
                },
            )
        )
        result.field_count += 1
        if li.arithmetic_ok is False:
            _add_warning(
                db,
                document.id,
                "line_item_arithmetic",
                f"Line {idx + 1}: quantity x rate does not equal the printed amount; quantity left empty "
                f"(likely misread). Raw: {li.raw[:120]}",
                page_number=li.page,
            )

    for w in parsed.warnings:
        _add_warning(db, document.id, w["code"], w["message"], page_number=w.get("page"))

    if parsed.document_type in invoices.INVOICE_LIKE_TYPES:
        recon = reconcile.reconcile_totals(
            parsed.line_items, parsed.fields, page_subtotals=parsed.page_subtotals
        )
        if recon.line_sum is not None:
            db.add(
                ExtractedField(
                    document_id=document.id,
                    name="line_items_sum",
                    value_text=str(recon.line_sum),
                    value_numeric=recon.line_sum,
                    source_metadata={"method": "reconciliation", "line_item_count": len(parsed.line_items)},
                )
            )
            result.field_count += 1
        db.add(
            ExtractedField(
                document_id=document.id,
                name="reconciliation",
                value_text=recon.as_dict()["status"],
                source_metadata=recon.as_dict(),
            )
        )
        result.field_count += 1
        if recon.discrepancy and recon.warning_message:
            _add_warning(
                db,
                document.id,
                "reconciliation_mismatch",
                recon.warning_message,
                details=recon.as_dict(),
            )

    document.page_count = result.page_count
    db.flush()
    result.warning_count = (
        db.query(ExtractionWarning).filter_by(document_id=document.id).count()
    )
    return result


def _process_image(
    db: Session,
    document: Document,
    path: Path,
    result: PipelineResult,
    parse_pages: list,
) -> PipelineResult:
    try:
        ocr_res = ocr.ocr_image_file(str(path), page_number=1)
    except Exception as exc:
        _add_warning(db, document.id, "ocr_failed", f"OCR failed: {exc}", page_number=1)
        result.warning_count += 1
        result.page_count = 1
        db.add(
            Page(
                document_id=document.id,
                page_number=1,
                text_content="",
                extraction_method="ocr",
            )
        )
        return result

    kept = handwriting.keep_readable_text(ocr_res.blocks)
    flags = handwriting.flag_uncertain_regions(ocr_res.blocks, 1)
    for fl in flags:
        _add_warning(
            db,
            document.id,
            "uncertain_ocr",
            f"Low-confidence text: {fl.text[:120]}",
            page_number=1,
            details={"confidence": fl.confidence, "bbox": fl.bbox, "reason": fl.reason},
        )
        result.warning_count += 1

    preview_key = None
    if ocr_res.image_bytes:
        preview_key = storage_service.save_bytes(
            document.firm_id,
            document.client_workspace_id,
            ocr_res.image_bytes,
            "preview.png",
        )

    page = Page(
        document_id=document.id,
        page_number=1,
        width=ocr_res.width,
        height=ocr_res.height,
        text_content=ocr_res.text,
        extraction_method="ocr",
        rotation=ocr_res.rotation,
        preview_storage_key=preview_key,
    )
    db.add(page)
    db.flush()

    parse_pages.append((1, ocr_res.text))
    _collect_rereads(result, ocr_res)

    result.page_count = 1
    result.full_text = ocr_res.text
    result.page_texts[1] = ocr_res.text
    result.blocks_by_page[1] = kept
    return result


def _process_pdf(
    db: Session,
    document: Document,
    path: Path,
    result: PipelineResult,
    parse_pages: list,
) -> PipelineResult:
    try:
        native_pages = native.extract_native_pdf(str(path))
    except Exception as exc:
        raise RuntimeError("Failed to open PDF: the file is corrupted or not a readable PDF") from exc

    if not native_pages:
        raise RuntimeError("PDF has no pages")

    texts: List[str] = []
    for npage in native_pages:
        page_number = npage.page_number
        method = "native"
        blocks = npage.blocks
        text = npage.text
        rotation = 0
        preview_key = None
        width, height = npage.width, npage.height

        if not native.page_has_selectable_text(npage):
            method = "ocr"
            try:
                ocr_res = ocr.ocr_pdf_page(str(path), page_number - 1)
                blocks = handwriting.keep_readable_text(ocr_res.blocks)
                text = ocr_res.text
                rotation = ocr_res.rotation
                width, height = ocr_res.width, ocr_res.height
                _collect_rereads(result, ocr_res)
                if ocr_res.image_bytes:
                    preview_key = storage_service.save_bytes(
                        document.firm_id,
                        document.client_workspace_id,
                        ocr_res.image_bytes,
                        f"p{page_number}.png",
                    )
                for fl in handwriting.flag_uncertain_regions(ocr_res.blocks, page_number):
                    _add_warning(
                        db,
                        document.id,
                        "uncertain_ocr",
                        f"Low-confidence text: {fl.text[:120]}",
                        page_number=page_number,
                        details={"confidence": fl.confidence, "bbox": fl.bbox},
                    )
            except Exception as exc:
                _add_warning(
                    db,
                    document.id,
                    "ocr_failed",
                    f"OCR failed on page {page_number}: {exc}",
                    page_number=page_number,
                )
                method = "native"
        else:
            # Still render a light preview for inspector
            try:
                img, _, _ = ocr.render_pdf_page(str(path), page_number - 1, dpi=100)
                preview_key = storage_service.save_bytes(
                    document.firm_id,
                    document.client_workspace_id,
                    ocr._to_png_bytes(img),
                    f"p{page_number}.png",
                )
            except Exception:
                preview_key = None

        page = Page(
            document_id=document.id,
            page_number=page_number,
            width=width,
            height=height,
            text_content=text,
            extraction_method=method,
            rotation=rotation,
            preview_storage_key=preview_key,
        )
        db.add(page)
        texts.append(text)
        result.page_texts[page_number] = text
        result.blocks_by_page[page_number] = blocks

        if method == "native" and npage.layout_text:
            parse_pages.append((page_number, npage.layout_text, text))
        else:
            parse_pages.append((page_number, text))

    result.page_count = len(native_pages)
    result.full_text = "\n\n".join(texts)

    # Tables
    extracted_tables = tables.extract_tables(str(path), "application/pdf")
    for et in extracted_tables:
        page_obj = (
            db.query(Page)
            .filter_by(document_id=document.id, page_number=et.page_number)
            .first()
        )
        tbl = TableExtraction(
            document_id=document.id,
            page_id=page_obj.id if page_obj else None,
            page_number=et.page_number,
            table_index=et.table_index,
            headers=et.headers,
            bbox=et.bbox,
        )
        db.add(tbl)
        db.flush()
        for r_idx, row in enumerate(et.rows):
            db.add(TableRow(table_id=tbl.id, row_index=r_idx, cells=row))
        result.table_count += 1

    return result
