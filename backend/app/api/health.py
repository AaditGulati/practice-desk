"""Health and metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, status

from app.auth.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.services import metrics

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/metrics")
def get_metrics(db: DbSession, user: CurrentUser, x_metrics_token: str | None = Header(default=None)) -> dict:
    # Counts span every firm, so outside development only operators holding METRICS_TOKEN may read them
    settings = get_settings()
    if not settings.is_development and (not settings.METRICS_TOKEN or x_metrics_token != settings.METRICS_TOKEN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Metrics are restricted to operators")
    return metrics.snapshot(db)
