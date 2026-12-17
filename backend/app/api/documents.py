"""Document upload and management endpoints."""

from __future__ import annotations

from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.core.logging import get_logger
from app.models.document import Document, ProcessingJob
from app.retrieval.indexer import bump_revision
from app.schemas.document import DocumentOut, JobOut, UploadResult
from app.services import authz
from app.services import documents as doc_service
from app.services import jobs as job_service
from app.services import storage as storage_service

router = APIRouter(prefix="/api", tags=["documents"])
logger = get_logger(__name__)


def _doc_out(doc: Document, job: ProcessingJob | None = None, deduplicated: bool = False) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        firm_id=doc.firm_id,
        client_workspace_id=doc.client_workspace_id,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        size_bytes=doc.size_bytes,
        content_sha256=doc.content_sha256,
        status=doc.status,
        page_count=doc.page_count,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        job_id=job.id if job else None,
        deduplicated=deduplicated,
        filename=doc.original_filename,
        stage=job.stage if job else None,
        failure_stage=job.failure_stage if job and doc.status == "failed" else None,
        error_message=job.last_error if job and doc.status == "failed" else None,
        attempts=job.attempt_count if job else None,
    )


@router.post(
    "/firms/{firm_id}/clients/{client_id}/documents",
    response_model=UploadResult,
)
async def upload_documents(
    firm_id: str,
    client_id: str,
    db: DbSession,
    user: CurrentUser,
    files: List[UploadFile] = File(...),
) -> UploadResult:
    authz.require_client_access(db, user, firm_id, client_id)
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    results, errors = doc_service.upload_batch(
        db, firm_id=firm_id, workspace_id=client_id, files=files
    )
    docs = [
        _doc_out(r["document"], r.get("job"), r.get("deduplicated", False)) for r in results
    ]
    return UploadResult(documents=docs, errors=errors)


@router.get(
    "/firms/{firm_id}/clients/{client_id}/documents",
    response_model=list[DocumentOut],
)
def list_documents(
    firm_id: str,
    client_id: str,
    db: DbSession,
    user: CurrentUser,
    status_filter: Optional[str] = None,
) -> list[DocumentOut]:
    authz.require_client_access(db, user, firm_id, client_id)
    q = select(Document).where(
        Document.firm_id == firm_id,
        Document.client_workspace_id == client_id,
    )
    if status_filter:
        q = q.where(Document.status == status_filter)
    q = q.order_by(Document.created_at.desc())
    docs = db.scalars(q).all()
    out = []
    for d in docs:
        job = job_service.get_latest_job(db, d.id)
        out.append(_doc_out(d, job))
    return out


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, db: DbSession, user: CurrentUser) -> DocumentOut:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    job = job_service.get_latest_job(db, doc.id)
    return _doc_out(doc, job)


@router.get("/documents/{document_id}/download")
def download_original(document_id: str, db: DbSession, user: CurrentUser):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    try:
        data = storage_service.read_bytes(doc.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Stored file missing") from None
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={"Content-Disposition": f"attachment; filename*=utf-8''{quote(doc.original_filename)}"},
    )


@router.get("/documents/{document_id}/job", response_model=JobOut)
def get_job(document_id: str, db: DbSession, user: CurrentUser) -> JobOut:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    job = job_service.get_latest_job(db, document_id)
    if not job:
        raise HTTPException(status_code=404, detail="No job found")
    return JobOut.model_validate(job)


@router.post("/documents/{document_id}/retry", response_model=DocumentOut)
def retry_document(document_id: str, db: DbSession, user: CurrentUser) -> DocumentOut:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    job = job_service.get_latest_job(db, document_id)
    if not job:
        job = job_service.enqueue(db, doc)
        doc.status = "queued"
        db.commit()
        db.refresh(job)
    else:
        try:
            job = job_service.retry_job(db, job)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.refresh(doc)
    return _doc_out(doc, job)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=None)
def delete_document(document_id: str, db: DbSession, user: CurrentUser):
    from fastapi import Response

    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)
    membership = authz.get_firm_membership(db, user, doc.firm_id)
    if membership is None or membership.role == "client_user":
        raise HTTPException(status_code=403, detail="Only firm staff can delete documents")
    stored = [doc.storage_key, *(p.preview_storage_key for p in doc.pages if p.preview_storage_key)]
    workspace_id = doc.client_workspace_id
    db.delete(doc)
    # Cached answers may cite this document; a new revision makes every cache key for the workspace stale
    bump_revision(db, workspace_id)
    db.commit()
    for key in stored:
        try:
            storage_service.delete_file(key)
        except OSError:
            logger.warning("Could not remove stored file for deleted document %s", document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
