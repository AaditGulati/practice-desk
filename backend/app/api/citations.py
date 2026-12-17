"""Citation detail for viewer highlighting."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.presenters import citation_extras
from app.auth.deps import CurrentUser, DbSession
from app.models.chat import Citation
from app.models.document import Document
from app.models.extraction import SearchableChunk
from app.schemas.chat import CitationDetailOut
from app.services import authz

router = APIRouter(prefix="/api/citations", tags=["citations"])


@router.get("/{citation_id}", response_model=CitationDetailOut)
def get_citation(citation_id: str, db: DbSession, user: CurrentUser) -> CitationDetailOut:
    citation = db.get(Citation, citation_id)
    if not citation:
        raise HTTPException(status_code=404, detail="Citation not found")
    doc = db.get(Document, citation.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    chunk = db.get(SearchableChunk, citation.chunk_id)
    if not chunk:
        raise HTTPException(status_code=404, detail="Chunk not found")
    page_number = citation.page_number or chunk.page_number
    extras = citation_extras(
        db,
        document_id=doc.id,
        page_number=page_number,
        bbox=citation.bbox or chunk.bbox,
        quote=citation.quote,
        content=chunk.content,
        filename=doc.original_filename,
    )
    return CitationDetailOut(
        id=citation.id,
        chunk_id=chunk.id,
        document_id=doc.id,
        page_number=page_number,
        quote=citation.quote,
        content=chunk.content,
        parent_section=chunk.parent_section,
        original_filename=doc.original_filename,
        firm_id=doc.firm_id,
        client_workspace_id=doc.client_workspace_id,
        **extras,
    )
