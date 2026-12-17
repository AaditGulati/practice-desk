"""Flag low-confidence OCR regions; keep readable text without inventing content."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from app.extraction.native import TextBlock


@dataclass
class HandwritingFlag:
    text: str
    bbox: dict
    page_number: int
    confidence: Optional[float]
    reason: str


LOW_CONF_THRESHOLD = 55.0


def flag_uncertain_regions(blocks: List[TextBlock], page_number: int) -> List[HandwritingFlag]:
    flags: List[HandwritingFlag] = []
    for b in blocks:
        if b.conf is None:
            continue
        if b.conf < LOW_CONF_THRESHOLD:
            flags.append(
                HandwritingFlag(
                    text=b.text,
                    bbox=b.bbox,
                    page_number=page_number,
                    confidence=b.conf,
                    reason="low_ocr_confidence",
                )
            )
    return flags


def keep_readable_text(blocks: List[TextBlock], min_conf: float = 20.0) -> List[TextBlock]:
    """Drop only garbage; retain uncertain but readable spans."""
    kept: List[TextBlock] = []
    for b in blocks:
        if not b.text or not b.text.strip():
            continue
        if b.conf is not None and b.conf < min_conf:
            continue
        kept.append(b)
    return kept
