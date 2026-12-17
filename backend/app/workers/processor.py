"""Orchestrate extract → index → ready for a claimed job."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.extraction.pipeline import process_document
from app.models.document import Document, ProcessingJob
from app.retrieval.indexer import index_document
from app.services import jobs as job_service
from app.services import metrics

logger = get_logger(__name__)


def process_job(db: Session, job: ProcessingJob) -> None:
    document = db.get(Document, job.document_id)
    if not document:
        job_service.fail(db, job, "Document missing", failure_stage="extraction")
        metrics.incr("jobs_failed")
        return

    try:
        job.stage = "extract"
        db.commit()
        pipeline = process_document(db, document)
        db.commit()

        job.stage = "index"
        db.commit()
        index_document(db, document, pipeline)
        db.commit()

        job_service.complete(db, job)
        metrics.incr("jobs_completed")
        logger.info("Job %s ready for document %s", job.id, document.id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Job %s failed", job.id)
        stage = job.stage or "extraction"
        failure_stage = "indexing" if stage == "index" else "extraction"
        db.rollback()
        # Re-load job after rollback
        job = db.get(ProcessingJob, job.id)
        if job:
            job_service.fail(db, job, _user_safe_message(exc), failure_stage=failure_stage)
        metrics.incr("jobs_failed")


_PATH_RE = re.compile(r"(?:[A-Za-z]:)?[\\/][^\s'\"]*[\\/][^\s'\"]+")


def _user_safe_message(exc: Exception) -> str:
    """Error text shown to users: no server paths, bounded length (full trace stays in the worker log)."""
    message = _PATH_RE.sub("<file>", str(exc)) or exc.__class__.__name__
    return message[:300]
