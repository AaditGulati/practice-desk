"""FTS + exact boosts for GSTIN-like and invoice-like tokens."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.retrieval import cache as retrieval_cache
from app.retrieval.indexer import get_revision

settings = get_settings()
logger = get_logger(__name__)

STOPWORDS = {
    "what", "who", "where", "when", "which", "the", "a", "an", "is", "are", "our", "for", "and", "or",
    "to", "of", "in", "on", "does", "do", "did", "listed", "belong", "belongs", "it", "its", "us", "we",
    "this", "that", "any", "was", "were", "has", "have", "with", "from", "by",
}
# General accounting/contract vocabulary, not tied to any document
SYNONYMS = {
    "gstin": ["GSTIN"],
    "supplier": ["supplier", "seller", "vendor"],
    "supplied": ["supplier", "seller", "vendor"],
    "manufacturer": ["manufacturer", "manufactured", "registrant"],
    "manufactured": ["manufacturer", "registrant"],
    "deadline": ["within", "days"],
    "claim": ["remedy", "request"],
    "invoice": ["invoice", "bill"],
}
PRECEDENCE_RE = re.compile(r"\b(?:overrides?|supersed(?:es|ed|e)|takes\s+precedence|prevails?)\b", re.I)


def _stem(word: str) -> str:
    w = word.lower()
    return w[:-1] if len(w) > 4 and w.endswith("s") else w


GSTIN_TOKEN_RE = re.compile(r"\b[0-9]{2}[A-Z0-9]{10}[A-Z0-9]{3}\b", re.I)
INVOICE_TOKEN_RE = re.compile(r"\b[A-Z]{1,5}[-/]?\d{2,6}[A-Z0-9/-]*\b", re.I)


@dataclass
class SearchHit:
    chunk_id: str
    document_id: str
    page_number: Optional[int]
    content: str
    parent_section: Optional[str]
    bbox: Optional[dict]
    score: float
    original_filename: Optional[str] = None


def _extract_boost_tokens(query: str) -> List[str]:
    tokens = []
    tokens.extend(GSTIN_TOKEN_RE.findall(query))
    tokens.extend(INVOICE_TOKEN_RE.findall(query))
    # Also boost long alphanumeric identifiers
    for t in re.findall(r"\b[A-Z0-9]{6,}\b", query, flags=re.I):
        if t not in tokens:
            tokens.append(t)
    return [t.upper() for t in tokens]


@dataclass
class SearchResult:
    hits: List[SearchHit]
    cache_status: str  # HIT | MISS


def search_workspace(
    db: Session,
    *,
    firm_id: str,
    client_workspace_id: str,
    query: str,
    document_ids: Optional[Sequence[str]] = None,
    limit: int = 12,
) -> SearchResult:
    norm_q = retrieval_cache.normalize_query(query)
    doc_filter = ",".join(sorted(document_ids)) if document_ids else "*"
    index_rev = get_revision(db, client_workspace_id)
    cache_key = retrieval_cache.make_key(
        firm_id, client_workspace_id, norm_q, doc_filter, index_rev
    )
    cached = retrieval_cache.get(cache_key)
    if cached is not None:
        return SearchResult(hits=cached, cache_status="HIT")

    boost_tokens = _extract_boost_tokens(query)
    # Significant keywords for OR-style matching (plainto_tsquery ANDs all terms)
    question_terms = [w for w in re.findall(r"[A-Za-z0-9-]{3,}", query) if w.lower() not in STOPWORDS]
    keywords = list(question_terms)
    for w in question_terms:
        keywords.extend(SYNONYMS.get(w.lower(), []))
    # Deduplicate preserving order
    seen = set()
    keywords = [k for k in keywords if not (k.lower() in seen or seen.add(k.lower()))]

    # Build OR tsquery: timber | GSTIN | supplier
    ts_parts = [re.sub(r"[^A-Za-z0-9-]", "", k).strip("-") for k in keywords]
    ts_parts = [p for p in ts_parts if re.search(r"[A-Za-z0-9]", p)]
    tsquery = " | ".join(ts_parts) if ts_parts else re.sub(r"\s+", " | ", query.strip()) or "document"

    params = {
        "workspace_id": client_workspace_id,
        "tsquery": tsquery,
        "limit": limit * 6,
        "firm_id": firm_id,
    }
    doc_clause = ""
    if document_ids:
        params["doc_ids"] = list(document_ids)
        doc_clause = "AND c.document_id = ANY(:doc_ids)"

    sql = f"""
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.page_number,
            c.content,
            c.parent_section,
            c.bbox,
            d.original_filename,
            ts_rank_cd(c.search_vector, to_tsquery('english', :tsquery)) AS rank
        FROM searchable_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE c.client_workspace_id = :workspace_id
          AND d.status = 'ready'
          AND d.firm_id = :firm_id
          {doc_clause}
          AND c.search_vector @@ to_tsquery('english', :tsquery)
        ORDER BY rank DESC NULLS LAST
        LIMIT :limit
    """

    try:
        # Savepoint: a tsquery syntax error must not abort the transaction the fallback query needs
        with db.begin_nested():
            rows = db.execute(text(sql), params).mappings().all()
    except Exception:
        logger.warning("Full-text query failed for %r; using keyword fallback", tsquery)
        rows = []

    # Fallback: ILIKE any keyword
    if not rows and keywords:
        like_clauses = " OR ".join([f"c.content ILIKE :kw{i}" for i in range(len(keywords[:6]))])
        like_params = {
            "workspace_id": client_workspace_id,
            "firm_id": firm_id,
            "limit": limit,
        }
        for i, kw in enumerate(keywords[:6]):
            like_params[f"kw{i}"] = f"%{kw}%"
        like_doc = ""
        if document_ids:
            like_params["doc_ids"] = list(document_ids)
            like_doc = "AND c.document_id = ANY(:doc_ids)"
        rows = db.execute(
            text(
                f"""
                SELECT
                    c.id AS chunk_id,
                    c.document_id,
                    c.page_number,
                    c.content,
                    c.parent_section,
                    c.bbox,
                    d.original_filename,
                    0.1 AS rank
                FROM searchable_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.client_workspace_id = :workspace_id
                  AND d.status = 'ready'
                  AND d.firm_id = :firm_id
                  {like_doc}
                  AND ({like_clauses})
                LIMIT :limit
                """
            ),
            like_params,
        ).mappings().all()

    q_stems = {_stem(w) for w in question_terms}
    hits: List[SearchHit] = []
    for r in rows:
        score = float(r["rank"] or 0)
        content = r["content"] or ""
        content_upper = content.upper()
        for tok in boost_tokens:
            if tok in content_upper:
                score += 2.5
        # Coverage: chunks that contain more of the question's own terms rank higher
        if q_stems:
            c_stems = {_stem(w) for w in re.findall(r"[A-Za-z0-9-]{3,}", content)}
            coverage = len(q_stems & c_stems) / len(q_stems)
            score += coverage
            if coverage >= 0.4 and PRECEDENCE_RE.search(content):
                score += 0.5
        hits.append(
            SearchHit(
                chunk_id=str(r["chunk_id"]),
                document_id=str(r["document_id"]),
                page_number=r["page_number"],
                content=r["content"],
                parent_section=r["parent_section"],
                bbox=r["bbox"],
                score=score,
                original_filename=r["original_filename"],
            )
        )

    hits.sort(key=lambda h: h.score, reverse=True)
    hits = hits[:limit]
    retrieval_cache.set(cache_key, hits)
    return SearchResult(hits=hits, cache_status="MISS")
