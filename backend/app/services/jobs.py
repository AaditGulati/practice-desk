"""PostgreSQL job queue with SKIP LOCKED leases."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.document import Document, ProcessingJob

logger = get_logger(__name__)


def _settings():
    return get_settings()


def enqueue(db: Session, document: Document) -> ProcessingJob:
    job = ProcessingJob(
        document_id=document.id,
        firm_id=document.firm_id,
        status="queued",
        stage="validate",
        attempt_count=0,
    )
    db.add(job)
    db.flush()
    return job


def requeue_for_document(db: Session, document: Document) -> ProcessingJob:
    job = ProcessingJob(
        document_id=document.id,
        firm_id=document.firm_id,
        status="queued",
        stage="validate",
        attempt_count=0,
    )
    db.add(job)
    db.flush()
    return job


def retry_job(db: Session, job: ProcessingJob) -> ProcessingJob:
    """User-initiated retry of a failed job; starts a fresh automatic-attempt budget.

    Only failed jobs can be retried, so repeated clicks cannot queue duplicate work.
    """
    if job.status in ("queued", "processing"):
        raise ValueError("Document is already queued or processing")
    if job.status != "failed":
        raise ValueError("Only failed documents can be retried")
    job.attempt_count = 0
    job.status = "queued"
    job.stage = "validate"
    job.lease_owner = None
    job.lease_expires_at = None
    job.last_error = None
    job.failure_stage = None
    job.started_at = None
    job.finished_at = None
    document = db.get(Document, job.document_id)
    if document:
        document.status = "queued"
    db.commit()
    db.refresh(job)
    return job


def reclaim_expired_leases(db: Session) -> int:
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.status == "processing",
            ProcessingJob.lease_expires_at.is_not(None),
            ProcessingJob.lease_expires_at < now,
        )
        .values(
            status="queued",
            lease_owner=None,
            lease_expires_at=None,
            last_error="Lease expired; requeued",
        )
    )
    db.commit()
    return result.rowcount or 0


def claim_next(db: Session, worker_id: str | None = None) -> Optional[ProcessingJob]:
    """Claim oldest queued job using FOR UPDATE SKIP LOCKED."""
    reclaim_expired_leases(db)
    owner = worker_id or f"worker-{uuid4().hex[:8]}"
    now = datetime.now(timezone.utc)
    cfg = _settings()
    lease_until = now + timedelta(seconds=cfg.JOB_LEASE_SECONDS)

    # Prefer FIFO; optional firm rotation via created_at is fair enough for take-home.
    row = db.execute(
        text(
            """
            SELECT id FROM processing_jobs
            WHERE status = 'queued'
              AND attempt_count < :max_attempts
            ORDER BY created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
            """
        ),
        {"max_attempts": cfg.JOB_MAX_ATTEMPTS},
    ).first()

    if not row:
        db.commit()
        return None

    job_id = row[0]
    job = db.get(ProcessingJob, job_id)
    if not job:
        db.commit()
        return None

    job.status = "processing"
    job.lease_owner = owner
    job.lease_expires_at = lease_until
    job.started_at = now
    job.attempt_count = (job.attempt_count or 0) + 1
    job.stage = job.stage or "extract"
    document = db.get(Document, job.document_id)
    if document:
        document.status = "processing"
    db.commit()
    db.refresh(job)
    return job


def heartbeat(db: Session, job: ProcessingJob, worker_id: str) -> None:
    if job.lease_owner != worker_id:
        return
    job.lease_expires_at = datetime.now(timezone.utc) + timedelta(seconds=_settings().JOB_LEASE_SECONDS)
    db.commit()


def complete(db: Session, job: ProcessingJob) -> None:
    now = datetime.now(timezone.utc)
    job.status = "ready"
    job.stage = "publish"
    job.lease_owner = None
    job.lease_expires_at = None
    job.finished_at = now
    job.last_error = None
    job.failure_stage = None
    document = db.get(Document, job.document_id)
    if document:
        document.status = "ready"
    db.commit()


def fail(db: Session, job: ProcessingJob, error: str, failure_stage: str | None = None) -> None:
    now = datetime.now(timezone.utc)
    maxed = job.attempt_count >= _settings().JOB_MAX_ATTEMPTS
    job.last_error = error[:4000]
    job.failure_stage = failure_stage
    job.lease_owner = None
    job.lease_expires_at = None
    if maxed:
        job.status = "failed"
        job.finished_at = now
        document = db.get(Document, job.document_id)
        if document:
            document.status = "failed"
    else:
        # Requeue for another attempt
        job.status = "queued"
        job.stage = "validate"
    db.commit()


def get_latest_job(db: Session, document_id: str) -> Optional[ProcessingJob]:
    return db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc())
    )
