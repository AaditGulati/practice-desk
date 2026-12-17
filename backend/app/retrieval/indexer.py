"""Replace searchable chunks transactionally; bump workspace index revision."""

from __future__ import annotations

from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.extraction.pipeline import PipelineResult
from app.models.document import Document, WorkspaceIndexRevision
from app.models.extraction import SearchableChunk, TableExtraction, TableRow
from app.retrieval.cache import invalidate_prefix
from app.retrieval.chunking import chunk_page_text, chunk_table_rows


def _ensure_revision(db: Session, workspace_id: str) -> WorkspaceIndexRevision:
    rev = (
        db.query(WorkspaceIndexRevision)
        .filter_by(client_workspace_id=workspace_id)
        .one_or_none()
    )
    if not rev:
        rev = WorkspaceIndexRevision(client_workspace_id=workspace_id, revision=0)
        db.add(rev)
        db.flush()
    return rev


def bump_revision(db: Session, workspace_id: str) -> int:
    rev = _ensure_revision(db, workspace_id)
    rev.revision = (rev.revision or 0) + 1
    db.flush()
    invalidate_prefix(f"{rev.client_workspace_id}")  # broad; keys start with firm_id
    # Also invalidate by scanning — cache keys are firm|client|...
    # Callers typically know firm_id; invalidate all for safety on small cache.
    from app.retrieval import cache as c

    c.clear()
    return rev.revision


def get_revision(db: Session, workspace_id: str) -> int:
    rev = (
        db.query(WorkspaceIndexRevision)
        .filter_by(client_workspace_id=workspace_id)
        .one_or_none()
    )
    return rev.revision if rev else 0


def index_document(db: Session, document: Document, pipeline: PipelineResult) -> int:
    # Delete existing chunks for document
    db.query(SearchableChunk).filter_by(document_id=document.id).delete(synchronize_session=False)
    db.flush()

    drafts = []
    for page_number, page_text in pipeline.page_texts.items():
        blocks = pipeline.blocks_by_page.get(page_number)
        drafts.extend(chunk_page_text(page_text, page_number, blocks=blocks))

    tables = db.query(TableExtraction).filter_by(document_id=document.id).all()
    for tbl in tables:
        rows = (
            db.query(TableRow)
            .filter_by(table_id=tbl.id)
            .order_by(TableRow.row_index)
            .all()
        )
        drafts.extend(
            chunk_table_rows(
                tbl.page_number,
                tbl.headers or [],
                [r.cells for r in rows],
            )
        )

    for d in drafts:
        chunk = SearchableChunk(
            document_id=document.id,
            client_workspace_id=document.client_workspace_id,
            page_number=d.page_number,
            chunk_type=d.chunk_type,
            parent_section=d.parent_section,
            content=d.content,
            bbox=d.bbox,
            is_uncertain=d.is_uncertain,
        )
        db.add(chunk)
    db.flush()

    # Update tsvector
    db.execute(
        sql_text(
            """
            UPDATE searchable_chunks
            SET search_vector = to_tsvector('english', coalesce(content, ''))
            WHERE document_id = :doc_id
            """
        ),
        {"doc_id": document.id},
    )

    revision = bump_revision(db, document.client_workspace_id)
    db.flush()
    return revision
