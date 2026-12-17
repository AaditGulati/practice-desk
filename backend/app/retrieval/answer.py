"""Evidence-grounded answers; never invent; optional OpenAI if configured."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.retrieval.search import SearchHit, search_workspace
from app.retrieval.structured import structured_answer

logger = get_logger(__name__)
settings = get_settings()

NOT_FOUND = "Not found in the indexed documents."


@dataclass
class AnswerCitation:
    chunk_id: str
    document_id: str
    page_number: Optional[int]
    bbox: Optional[dict]
    quote: str


@dataclass
class AnswerResult:
    answer: str
    citations: List[AnswerCitation]
    evidence_ids: List[str]
    used_llm: bool = False
    cache_status: str = "MISS"
    cache_hit: bool = False


STOPWORDS = {
    "what", "which", "who", "whom", "when", "where", "why", "how", "does", "do", "did", "is", "are", "was",
    "were", "the", "a", "an", "for", "of", "to", "in", "on", "and", "or", "our", "we", "us", "it", "its",
    "this", "that", "there", "any", "listed", "list", "show", "tell", "give", "me", "please", "from", "with",
    "by", "be", "been", "has", "have", "had", "can", "could", "should", "would", "about",
}
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")


def _terms(text: str) -> List[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", (text or "").lower()):
        if w in STOPWORDS or len(w) < 3:
            continue
        out.append(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return list(dict.fromkeys(out))


def _absent_terms(db: Session, client_workspace_id: str, terms: Sequence[str]) -> List[str]:
    """Question terms that occur nowhere in the workspace's indexed text."""
    absent = []
    for t in terms:
        if len(t) < 4:
            continue
        found = db.execute(
            sql_text(
                "SELECT 1 FROM searchable_chunks c JOIN documents d ON d.id = c.document_id "
                "WHERE c.client_workspace_id = :ws AND d.status = 'ready' AND c.content ILIKE :p LIMIT 1"
            ),
            {"ws": client_workspace_id, "p": f"%{t}%"},
        ).first()
        if not found:
            absent.append(t)
    return absent


def _citation(h: SearchHit, quote: Optional[str] = None) -> AnswerCitation:
    return AnswerCitation(
        chunk_id=h.chunk_id,
        document_id=h.document_id,
        page_number=h.page_number,
        bbox=h.bbox,
        quote=(quote or h.content.strip())[:280],
    )


def _assemble_from_evidence(question: str, hits: List[SearchHit], absent: Sequence[str]) -> AnswerResult:
    """Extractive answer: the best-matching sentence across the top evidence, or NOT_FOUND."""
    top = [h for h in hits if h.content and h.content.strip()][:8]
    q_terms = _terms(question)
    if not top or not q_terms or absent:
        return AnswerResult(answer=NOT_FOUND, citations=[], evidence_ids=[])

    best = None
    for rank, h in enumerate(top):
        flat = " ".join(h.content.split())
        for sentence in SENTENCE_SPLIT_RE.split(flat):
            s_terms = set(_terms(sentence))
            overlap = sum(1 for t in q_terms if t in s_terms)
            key = (overlap, -rank, -len(sentence))
            if overlap and (best is None or key > best[0]):
                best = (key, sentence.strip(), h)
    needed = max(1, (len(q_terms) + 1) // 2)
    if best is None or best[0][0] < needed:
        return AnswerResult(answer=NOT_FOUND, citations=[], evidence_ids=[])

    _, sentence, hit = best
    citations = [_citation(hit, sentence)]
    for h in top:
        if h.chunk_id != hit.chunk_id and len(citations) < 3 and set(_terms(h.content)) & set(q_terms):
            citations.append(_citation(h))
    return AnswerResult(
        answer=f"{sentence} ({hit.original_filename or 'source'}, page {hit.page_number})",
        citations=citations,
        evidence_ids=[h.chunk_id for h in top],
        used_llm=False,
    )


def _validate_citations(
    citations: List[AnswerCitation], allowed_ids: set[str]
) -> List[AnswerCitation]:
    return [c for c in citations if c.chunk_id in allowed_ids]


async def _llm_answer(question: str, hits: List[SearchHit]) -> Optional[AnswerResult]:
    if not settings.OPENAI_API_KEY:
        return None
    try:
        import httpx

        evidence = []
        for i, h in enumerate(hits[:8]):
            evidence.append(
                {
                    "id": h.chunk_id,
                    "document": h.original_filename,
                    "page": h.page_number,
                    "section": h.parent_section,
                    "text": h.content[:800],
                }
            )
        system = (
            "You answer questions using ONLY the provided evidence snippets. "
            "If the evidence is insufficient, reply exactly: "
            f'"{NOT_FOUND}" '
            "Do not invent facts. Cite evidence by returning JSON with keys "
            "answer and citation_ids (list of evidence id strings)."
        )
        user = {"question": question, "evidence": evidence}
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{settings.OPENAI_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={
                    "model": settings.OPENAI_MODEL,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": str(user)},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            import json

            parsed = json.loads(content)
            answer = (parsed.get("answer") or "").strip() or NOT_FOUND
            cite_ids = parsed.get("citation_ids") or []
            allowed = {h.chunk_id for h in hits}
            cite_ids = [c for c in cite_ids if c in allowed]
            by_id = {h.chunk_id: h for h in hits}
            citations = []
            for cid in cite_ids:
                h = by_id[cid]
                citations.append(
                    AnswerCitation(
                        chunk_id=h.chunk_id,
                        document_id=h.document_id,
                        page_number=h.page_number,
                        bbox=h.bbox,
                        quote=h.content[:280],
                    )
                )
            if answer != NOT_FOUND and not citations and hits:
                # Attach top evidence if model forgot citations but answered
                h = hits[0]
                citations.append(
                    AnswerCitation(
                        chunk_id=h.chunk_id,
                        document_id=h.document_id,
                        page_number=h.page_number,
                        bbox=h.bbox,
                        quote=h.content[:280],
                    )
                )
            return AnswerResult(
                answer=answer,
                citations=citations,
                evidence_ids=[h.chunk_id for h in hits],
                used_llm=True,
            )
    except Exception:
        logger.exception("LLM answer failed; falling back to extractive")
        return None


async def answer_question(
    db: Session,
    *,
    firm_id: str,
    client_workspace_id: str,
    question: str,
    document_ids: Optional[Sequence[str]] = None,
) -> AnswerResult:
    result = search_workspace(
        db,
        firm_id=firm_id,
        client_workspace_id=client_workspace_id,
        query=question,
        document_ids=document_ids,
    )
    hits = result.hits
    cache_status = result.cache_status

    def finish(res: AnswerResult) -> AnswerResult:
        res.cache_status = cache_status
        res.cache_hit = cache_status == "HIT"
        return res

    structured = structured_answer(
        db,
        firm_id=firm_id,
        client_workspace_id=client_workspace_id,
        question=question,
        hits=hits,
        document_ids=document_ids,
    )
    if structured is not None:
        return finish(
            AnswerResult(
                answer=structured.answer,
                citations=[
                    AnswerCitation(
                        chunk_id=c.chunk.id,
                        document_id=c.chunk.document_id,
                        page_number=c.chunk.page_number,
                        bbox=c.chunk.bbox,
                        quote=c.quote[:280],
                    )
                    for c in structured.citations
                ],
                evidence_ids=[c.chunk.id for c in structured.citations],
            )
        )

    if not hits:
        return finish(AnswerResult(answer=NOT_FOUND, citations=[], evidence_ids=[]))

    absent = _absent_terms(db, client_workspace_id, _terms(question))
    if absent:
        return finish(AnswerResult(answer=NOT_FOUND, citations=[], evidence_ids=[]))

    llm = await _llm_answer(question, hits)
    if llm is not None:
        allowed = {h.chunk_id for h in hits}
        llm.citations = _validate_citations(llm.citations, allowed)
        return finish(llm)

    return finish(_assemble_from_evidence(question, hits, absent))
