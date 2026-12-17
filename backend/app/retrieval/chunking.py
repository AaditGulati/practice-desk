"""Chunk lines/paragraphs/clauses/table rows with parent section context."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

SECTION_RE = re.compile(
    r"^(?:section\s+(\d+)|(\d+)\.\s+|schedule\s+([A-Z])|clause\s+(\d+))",
    re.I,
)


@dataclass
class ChunkDraft:
    page_number: Optional[int]
    chunk_type: str
    parent_section: Optional[str]
    content: str
    bbox: Optional[Dict[str, Any]] = None
    is_uncertain: bool = False


def _detect_section(line: str, current: Optional[str]) -> Optional[str]:
    m = SECTION_RE.match(line.strip())
    if not m:
        return current
    if m.group(1):
        return f"Section {m.group(1)}"
    if m.group(2):
        return f"Section {m.group(2)}"
    if m.group(3):
        return f"Schedule {m.group(3)}"
    if m.group(4):
        return f"Clause {m.group(4)}"
    return current


def chunk_page_text(
    text: str,
    page_number: int,
    blocks: Optional[list] = None,
) -> List[ChunkDraft]:
    chunks: List[ChunkDraft] = []
    parent: Optional[str] = None

    # Prefer block-level chunks when available
    if blocks:
        for b in blocks:
            line = (b.text if hasattr(b, "text") else str(b)).strip()
            if not line:
                continue
            parent = _detect_section(line, parent)
            conf = getattr(b, "conf", None)
            uncertain = conf is not None and conf < 55
            ctype = "clause" if SECTION_RE.match(line) else "paragraph"
            chunks.append(
                ChunkDraft(
                    page_number=page_number,
                    chunk_type=ctype,
                    parent_section=parent,
                    content=line,
                    bbox=getattr(b, "bbox", None),
                    is_uncertain=uncertain,
                )
            )
        return chunks

    paragraphs = re.split(r"\n\s*\n", text)
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        for line in lines:
            parent = _detect_section(line, parent)
        joined = "\n".join(lines)
        ctype = "clause" if any(SECTION_RE.match(ln) for ln in lines) else "paragraph"
        chunks.append(
            ChunkDraft(
                page_number=page_number,
                chunk_type=ctype,
                parent_section=parent,
                content=joined,
            )
        )
    return chunks


def chunk_table_rows(
    page_number: int,
    headers: List[str],
    rows: List[List[Any]],
    parent_section: Optional[str] = None,
) -> List[ChunkDraft]:
    out: List[ChunkDraft] = []
    header_line = " | ".join(str(h) for h in (headers or []))
    for row in rows:
        cells = [str(c) for c in row]
        if header_line:
            content = f"{header_line}\n" + " | ".join(cells)
        else:
            content = " | ".join(cells)
        if not content.strip():
            continue
        out.append(
            ChunkDraft(
                page_number=page_number,
                chunk_type="table_row",
                parent_section=parent_section or "table",
                content=content.strip(),
            )
        )
    return out
