"""Native PDF text extraction via PyMuPDF with bounding boxes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TextBlock:
    text: str
    bbox: Dict[str, float]  # x0, y0, x1, y1 — top-left origin, PDF points
    page_number: int
    block_no: int = 0
    conf: Optional[float] = None


@dataclass
class NativePageResult:
    page_number: int
    width: float
    height: float
    blocks: List[TextBlock] = field(default_factory=list)
    text: str = ""
    char_count: int = 0
    # Words regrouped into visual lines (same baseline, left-to-right); used for field parsing
    layout_text: str = ""


def _bbox_dict(x0: float, y0: float, x1: float, y1: float) -> Dict[str, float]:
    return {"x0": float(x0), "y0": float(y0), "x1": float(x1), "y1": float(y1)}


def _layout_lines(words: List[Any], tolerance: float = 3.0) -> str:
    """Group PyMuPDF words (x0, y0, x1, y1, text, ...) into visual rows by vertical centre."""
    rows: List[Dict[str, Any]] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        centre = (w[1] + w[3]) / 2
        if rows and abs(rows[-1]["centre"] - centre) <= tolerance:
            rows[-1]["words"].append(w)
        else:
            rows.append({"centre": centre, "words": [w]})
    lines = []
    for row in rows:
        ordered = sorted(row["words"], key=lambda w: w[0])
        lines.append(" ".join(str(w[4]) for w in ordered))
    return "\n".join(lines)


def extract_native_pdf(path: str) -> List[NativePageResult]:
    import fitz

    results: List[NativePageResult] = []
    doc = fitz.open(path)
    try:
        for i, page in enumerate(doc):
            page_number = i + 1
            width, height = float(page.rect.width), float(page.rect.height)
            blocks: List[TextBlock] = []
            # dict blocks: type 0 = text
            raw = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
            block_no = 0
            texts: List[str] = []
            for block in raw.get("blocks", []):
                if block.get("type") != 0:
                    continue
                lines_text: List[str] = []
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_str = "".join(s.get("text", "") for s in spans).strip()
                    if line_str:
                        lines_text.append(line_str)
                text = "\n".join(lines_text).strip()
                if not text:
                    continue
                bbox = block.get("bbox", [0, 0, 0, 0])
                blocks.append(
                    TextBlock(
                        text=text,
                        bbox=_bbox_dict(bbox[0], bbox[1], bbox[2], bbox[3]),
                        page_number=page_number,
                        block_no=block_no,
                    )
                )
                texts.append(text)
                block_no += 1
            full = "\n".join(texts)
            results.append(
                NativePageResult(
                    page_number=page_number,
                    width=width,
                    height=height,
                    blocks=blocks,
                    text=full,
                    char_count=len(full.replace(" ", "").replace("\n", "")),
                    layout_text=_layout_lines(page.get_text("words")),
                )
            )
    finally:
        doc.close()
    return results


def page_has_selectable_text(native: NativePageResult, min_chars: int = 40) -> bool:
    return native.char_count >= min_chars
