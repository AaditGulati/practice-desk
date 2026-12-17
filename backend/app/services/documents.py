"""Document upload validation, dedup, and job creation."""

from __future__ import annotations

import hashlib
import io
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.document import Document, ProcessingJob
from app.services import jobs as job_service
from app.services import storage as storage_service

logger = get_logger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def _settings():
    return get_settings()


def _ext(filename: str) -> str:
    if "." not in filename:
        return ""
    return "." + filename.rsplit(".", 1)[-1].lower()


def _guess_content_type(filename: str, declared: str | None) -> str:
    ext = _ext(filename)
    if ext == ".pdf":
        return "application/pdf"
    if ext == ".png":
        return "image/png"
    if ext in {".jpg", ".jpeg"}:
        return "image/jpeg"
    return (declared or "application/octet-stream").split(";")[0].strip().lower()


def _count_pages(data: bytes, content_type: str) -> int | None:
    """Return page count, or None if the PDF is damaged (accepted, fails in worker)."""
    if content_type.startswith("image/"):
        return 1
    try:
        import fitz

        doc = fitz.open(stream=data, filetype="pdf")
        try:
            return doc.page_count
        finally:
            doc.close()
    except Exception as exc:
        logger.warning("PDF page count failed (will queue as damaged): %s", exc)
        return None


def _workspace_pdf_count(db: Session, workspace_id: str) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.client_workspace_id == workspace_id,
                Document.content_type == "application/pdf",
                Document.status != "failed",
            )
        )
        or 0
    )


def validate_and_read(file: UploadFile, workspace_id: str, db: Session) -> tuple[bytes, str, str, int]:
    filename = file.filename or "upload.bin"
    ext = _ext(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext or 'unknown'}")

    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    cfg = _settings()
    if len(data) > cfg.MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail=f"File exceeds {cfg.MAX_FILE_BYTES} bytes")

    content_type = _guess_content_type(filename, file.content_type)
    if content_type == "image/jpg":
        content_type = "image/jpeg"
    if content_type not in {"application/pdf", "image/png", "image/jpeg"}:
        raise HTTPException(status_code=400, detail=f"Unsupported content type: {content_type}")

    if content_type.startswith("image/"):
        try:
            from PIL import Image

            img = Image.open(io.BytesIO(data))
            w, h = img.size
            if max(w, h) > cfg.MAX_IMAGE_LONG_EDGE:
                raise HTTPException(
                    status_code=400,
                    detail=f"Image long edge exceeds {cfg.MAX_IMAGE_LONG_EDGE}px",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid or unreadable image file") from exc

    page_count = _count_pages(data, content_type)
    if page_count is not None and page_count > cfg.MAX_PAGES:
        raise HTTPException(status_code=400, detail=f"Document exceeds {cfg.MAX_PAGES} pages")

    if content_type == "application/pdf":
        current = _workspace_pdf_count(db, workspace_id)
        if current >= cfg.MAX_PDFS_PER_WORKSPACE:
            raise HTTPException(
                status_code=400,
                detail=f"Workspace already has {cfg.MAX_PDFS_PER_WORKSPACE} PDFs",
            )

    # page_count may be None for intentionally damaged PDFs — worker fails extraction
    return data, filename, content_type, page_count or 0


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upload_document(
    db: Session,
    *,
    firm_id: str,
    workspace_id: str,
    file: UploadFile,
) -> tuple[Document, ProcessingJob | None, bool]:
    """
    Returns (document, job_or_None, deduplicated).
    Dedup: Ready/Processing/Queued → return existing; Failed → allow requeue.
    """
    data, filename, content_type, page_count = validate_and_read(file, workspace_id, db)
    digest = sha256_hex(data)

    existing = db.scalar(
        select(Document).where(
            Document.client_workspace_id == workspace_id,
            Document.content_sha256 == digest,
        )
    )
    if existing:
        if existing.status in {"ready", "processing", "queued"}:
            latest_job = db.scalar(
                select(ProcessingJob)
                .where(ProcessingJob.document_id == existing.id)
                .order_by(ProcessingJob.created_at.desc())
            )
            return existing, latest_job, True
        if existing.status == "failed":
            job = job_service.requeue_for_document(db, existing)
            existing.status = "queued"
            db.commit()
            db.refresh(existing)
            return existing, job, True

    storage_key = storage_service.save_bytes(firm_id, workspace_id, data, filename)
    doc = Document(
        firm_id=firm_id,
        client_workspace_id=workspace_id,
        storage_key=storage_key,
        original_filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        content_sha256=digest,
        status="queued",
        page_count=page_count,
    )
    try:
        db.add(doc)
        db.flush()
        job = job_service.enqueue(db, doc)
        db.commit()
    except IntegrityError:
        # Lost a race with a concurrent upload of the same bytes; the unique index picked the winner.
        db.rollback()
        storage_service.delete_file(storage_key)
        winner = db.scalar(
            select(Document).where(
                Document.client_workspace_id == workspace_id,
                Document.content_sha256 == digest,
            )
        )
        if winner is None:
            raise
        return winner, job_service.get_latest_job(db, winner.id), True
    db.refresh(doc)
    db.refresh(job)
    return doc, job, False


def upload_batch(
    db: Session,
    *,
    firm_id: str,
    workspace_id: str,
    files: list[UploadFile],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    results: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for f in files:
        try:
            doc, job, deduped = upload_document(db, firm_id=firm_id, workspace_id=workspace_id, file=f)
            results.append(
                {
                    "document": doc,
                    "job": job,
                    "deduplicated": deduped,
                }
            )
        except HTTPException as exc:
            errors.append({"filename": f.filename, "detail": exc.detail})
        except Exception as exc:  # noqa: BLE001
            logger.exception("Upload failed for %s", f.filename)
            errors.append({"filename": f.filename, "detail": "Upload failed; the file was not stored"})
    return results, errors
