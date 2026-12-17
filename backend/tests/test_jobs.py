"""Job queue state transitions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.document import Document, ProcessingJob
from app.services import jobs as job_service


def test_claim_complete_fail(db):
    from app.models.firm import ClientWorkspace, Firm
    from uuid import uuid4

    firm = Firm(id=str(uuid4()), name="J")
    db.add(firm)
    db.flush()
    ws = ClientWorkspace(id=str(uuid4()), firm_id=firm.id, name="C")
    db.add(ws)
    db.flush()
    doc = Document(
        id=str(uuid4()),
        firm_id=firm.id,
        client_workspace_id=ws.id,
        storage_key="x/y/z.pdf",
        original_filename="z.pdf",
        content_type="application/pdf",
        size_bytes=10,
        content_sha256="a" * 64,
        status="queued",
    )
    db.add(doc)
    db.flush()
    job = job_service.enqueue(db, doc)
    db.commit()

    # Drain any leftover queued jobs from earlier tests so claim is deterministic
    while True:
        claimed = job_service.claim_next(db, worker_id="w1")
        assert claimed is not None
        if claimed.id == job.id:
            break
        job_service.complete(db, claimed)
    assert claimed.status == "processing"
    assert claimed.attempt_count == 1

    job_service.complete(db, claimed)
    db.refresh(claimed)
    db.refresh(doc)
    assert claimed.status == "ready"
    assert doc.status == "ready"

    # New job for fail path
    doc2 = Document(
        id=str(uuid4()),
        firm_id=firm.id,
        client_workspace_id=ws.id,
        storage_key="x/y/z2.pdf",
        original_filename="z2.pdf",
        content_type="application/pdf",
        size_bytes=10,
        content_sha256="b" * 64,
        status="queued",
    )
    db.add(doc2)
    db.flush()
    job2 = job_service.enqueue(db, doc2)
    db.commit()

    from app.core.config import get_settings

    settings = get_settings()
    claimed2 = job_service.claim_next(db, worker_id="w1")
    assert claimed2 is not None
    # Force max attempts
    claimed2.attempt_count = settings.JOB_MAX_ATTEMPTS
    job_service.fail(db, claimed2, "boom", failure_stage="extraction")
    db.refresh(claimed2)
    db.refresh(doc2)
    assert claimed2.status == "failed"
    assert doc2.status == "failed"
    assert claimed2.failure_stage == "extraction"


def test_manual_retry_only_for_failed_and_resets_budget(db):
    from uuid import uuid4

    import pytest

    from app.core.config import get_settings
    from app.models.firm import ClientWorkspace, Firm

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
        storage_key="x/y/retry.pdf",
        original_filename="retry.pdf",
        content_type="application/pdf",
        size_bytes=10,
        content_sha256="e" * 64,
        status="processing",
    )
    db.add(doc)
    db.flush()
    job = ProcessingJob(document_id=doc.id, firm_id=firm.id, status="processing", attempt_count=1)
    db.add(job)
    db.commit()

    with pytest.raises(ValueError):
        job_service.retry_job(db, job)

    job.attempt_count = get_settings().JOB_MAX_ATTEMPTS
    job_service.fail(db, job, "injected", failure_stage="indexing")
    db.refresh(doc)
    assert doc.status == "failed"

    job_service.retry_job(db, job)
    db.refresh(job)
    db.refresh(doc)
    assert job.status == "queued" and job.attempt_count == 0 and job.failure_stage is None
    assert doc.status == "queued"
    with pytest.raises(ValueError):
        job_service.retry_job(db, job)


def test_lease_expiry_requeues(db):
    from uuid import uuid4

    from app.models.firm import ClientWorkspace, Firm

    firm = Firm(id=str(uuid4()), name="L")
    db.add(firm)
    db.flush()
    ws = ClientWorkspace(id=str(uuid4()), firm_id=firm.id, name="C")
    db.add(ws)
    db.flush()
    doc = Document(
        id=str(uuid4()),
        firm_id=firm.id,
        client_workspace_id=ws.id,
        storage_key="x/y/lease.pdf",
        original_filename="lease.pdf",
        content_type="application/pdf",
        size_bytes=10,
        content_sha256="c" * 64,
        status="processing",
    )
    db.add(doc)
    db.flush()
    job = ProcessingJob(
        document_id=doc.id,
        firm_id=firm.id,
        status="processing",
        attempt_count=1,
        lease_owner="dead-worker",
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    db.add(job)
    db.commit()

    n = job_service.reclaim_expired_leases(db)
    assert n >= 1
    db.refresh(job)
    assert job.status == "queued"
