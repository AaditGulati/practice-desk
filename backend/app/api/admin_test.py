"""Test-only failure injection — gated by ENV or FAIL_INJECT_TOKEN."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.models.document import Document, ProcessingJob
from app.services import authz
from app.services import jobs as job_service

router = APIRouter(prefix="/api/admin/test", tags=["admin-test"])
settings = get_settings()


class FailInjectRequest(BaseModel):
    document_id: str
    failure_stage: str = "extraction"  # extraction|indexing
    message: str = "Injected failure for testing"


def _authorized(token: str | None) -> bool:
    if settings.is_development:
        return True
    if settings.FAIL_INJECT_TOKEN and token and token == settings.FAIL_INJECT_TOKEN:
        return True
    return False


@router.post("/fail-inject")
def fail_inject(
    body: FailInjectRequest,
    db: DbSession,
    user: CurrentUser,
    x_fail_inject_token: str | None = Header(default=None),
) -> dict:
    if not _authorized(x_fail_inject_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Failure injection disabled")

    doc = db.get(Document, body.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    authz.require_client_access(db, user, doc.firm_id, doc.client_workspace_id)

    job = job_service.get_latest_job(db, doc.id)
    if not job:
        raise HTTPException(status_code=404, detail="No job")

    # Force fail at max attempts so status becomes failed
    job.attempt_count = settings.JOB_MAX_ATTEMPTS
    job_service.fail(db, job, body.message, failure_stage=body.failure_stage)
    return {"ok": True, "document_id": doc.id, "job_id": job.id, "status": "failed"}
