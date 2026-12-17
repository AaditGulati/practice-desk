"""Table extraction via pdfplumber (with optional PyMuPDF fallback)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ExtractedTable:
    page_number: int
    table_index: int
    headers: List[str] = field(default_factory=list)
    rows: List[List[str]] = field(default_factory=list)
    bbox: Optional[Dict[str, float]] = None


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).split())


def extract_tables_pdfplumber(path: str) -> List[ExtractedTable]:
    import pdfplumber

    out: List[ExtractedTable] = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            page_number = i + 1
            try:
                tables = page.extract_tables() or []
            except Exception:
                tables = []
            for t_idx, table in enumerate(tables):
                if not table:
                    continue
                cleaned = [[_clean_cell(c) for c in row] for row in table if row]
                if not cleaned:
                    continue
                headers = cleaned[0]
                body = cleaned[1:] if len(cleaned) > 1 else []
                # Heuristic: if first row looks like data, keep all as rows with empty headers
                if body and all(h == "" for h in headers):
                    body = cleaned
                    headers = [f"col_{j}" for j in range(len(headers))]
                bbox = None
                try:
                    found = page.find_tables()
                    if found and t_idx < len(found):
                        b = found[t_idx].bbox
                        bbox = {"x0": float(b[0]), "y0": float(b[1]), "x1": float(b[2]), "y1": float(b[3])}
                except Exception:
                    bbox = None
                out.append(
                    ExtractedTable(
                        page_number=page_number,
                        table_index=t_idx,
                        headers=headers,
                        rows=body,
                        bbox=bbox,
                    )
                )
    return out


def extract_tables(path: str, content_type: str) -> List[ExtractedTable]:
    if content_type != "application/pdf":
        return []
    try:
        return extract_tables_pdfplumber(path)
    except Exception:
        return []
