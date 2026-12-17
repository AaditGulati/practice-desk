"""Retrieval no-answer and cache invalidation."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from app.models.document import Document, WorkspaceIndexRevision
from app.models.extraction import SearchableChunk
from app.models.firm import ClientWorkspace, Firm
from app.retrieval import cache as retrieval_cache
from app.retrieval.answer import NOT_FOUND, answer_question
from app.retrieval.indexer import bump_revision, get_revision
from app.retrieval.search import search_workspace


def _seed_workspace(db):
    firm = Firm(id=str(uuid4()), name="R")
    db.add(firm)
    db.flush()
    ws = ClientWorkspace(id=str(uuid4()), firm_id=firm.id, name="C")
    db.add(ws)
    db.flush()
    doc = Document(
        id=str(uuid4()),
        firm_id=firm.id,
        client_workspace_id=ws.id,
        storage_key="a/b/c.pdf",
        original_filename="note.pdf",
        content_type="application/pdf",
        size_bytes=100,
        content_sha256="d" * 64,
        status="ready",
        page_count=1,
    )
    db.add(doc)
    db.flush()
    chunk = SearchableChunk(
        document_id=doc.id,
        client_workspace_id=ws.id,
        page_number=1,
        chunk_type="paragraph",
        parent_section="Section 1",
        content="Delayed temperature-controlled shipment remedy within 14 calendar days.",
    )
    db.add(chunk)
    db.flush()
    db.execute(
        __import__("sqlalchemy").text(
            "UPDATE searchable_chunks SET search_vector = to_tsvector('english', content) WHERE id = :id"
        ),
        {"id": chunk.id},
    )
    bump_revision(db, ws.id)
    db.commit()
    return firm, ws, doc, chunk


def test_no_answer_when_insufficient(db):
    firm, ws, doc, chunk = _seed_workspace(db)
    result = asyncio.run(
        answer_question(
            db,
            firm_id=firm.id,
            client_workspace_id=ws.id,
            question="What is the CEO's middle name?",
        )
    )
    assert result.answer == NOT_FOUND


def test_cache_invalidation_on_revision_bump(db):
    firm, ws, doc, chunk = _seed_workspace(db)
    retrieval_cache.clear()

    hits1 = search_workspace(
        db,
        firm_id=firm.id,
        client_workspace_id=ws.id,
        query="temperature-controlled",
    )
    assert hits1.hits
    assert hits1.cache_status == "MISS"
    stats1 = retrieval_cache.stats()

    # Second search should hit cache
    hits2 = search_workspace(
        db,
        firm_id=firm.id,
        client_workspace_id=ws.id,
        query="temperature-controlled",
    )
    assert hits2.hits
    assert hits2.cache_status == "HIT"
    stats2 = retrieval_cache.stats()
    assert stats2["hits"] >= stats1["hits"] + 1

    rev_before = get_revision(db, ws.id)
    bump_revision(db, ws.id)
    db.commit()
    assert get_revision(db, ws.id) == rev_before + 1

    # After bump, cache cleared — next call is a miss path that still works
    hits3 = search_workspace(
        db,
        firm_id=firm.id,
        client_workspace_id=ws.id,
        query="temperature-controlled",
    )
    assert hits3.hits
    assert hits3.cache_status == "MISS"
