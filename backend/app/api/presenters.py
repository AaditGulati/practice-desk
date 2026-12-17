"""Shared response shaping for the React client (normalized boxes, citation extras)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.extraction import Page


def page_size(db: Session, document_id: str, page_number: Optional[int]) -> Optional[tuple[float, float]]:
    if page_number is None:
        return None
    page = db.scalar(select(Page).where(Page.document_id == document_id, Page.page_number == page_number))
    if not page or not page.width or not page.height:
        return None
    return float(page.width), float(page.height)


def normalized_bbox(
    db: Session, document_id: str, page_number: Optional[int], bbox: Optional[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """Convert stored top-left-origin page coordinates (x0, y0, x1, y1) into 0-1 fractions so the
    viewer can overlay them on a preview rendered at any resolution."""
    if not bbox or not all(k in bbox for k in ("x0", "y0", "x1", "y1")):
        return None
    size = page_size(db, document_id, page_number)
    if not size:
        return None
    w, h = size
    x0, y0, x1, y1 = (float(bbox[k]) for k in ("x0", "y0", "x1", "y1"))
    return {
        "x": max(0.0, x0 / w),
        "y": max(0.0, y0 / h),
        "width": max(0.0, (x1 - x0) / w),
        "height": max(0.0, (y1 - y0) / h),
        "normalized": True,
        "source": {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "units": "page", "origin": "top-left"},
    }


def citation_extras(
    db: Session,
    *,
    document_id: str,
    page_number: Optional[int],
    bbox: Optional[Dict[str, Any]],
    quote: Optional[str],
    content: Optional[str],
    filename: Optional[str],
) -> Dict[str, Any]:
    return {
        "page": page_number,
        "passage": quote or content,
        "document_filename": filename,
        "bbox": normalized_bbox(db, document_id, page_number, bbox),
        "page_image_url": f"/api/documents/{document_id}/pages/{page_number}/preview" if page_number else None,
    }
