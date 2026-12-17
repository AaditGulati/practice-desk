"""In-memory counters + DB queue statistics."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import ProcessingJob
from app.retrieval import cache as retrieval_cache

_lock = threading.Lock()
_counters: Dict[str, int] = defaultdict(int)
_started_at = time.time()


def incr(name: str, amount: int = 1) -> None:
    with _lock:
        _counters[name] += amount


def get_counters() -> Dict[str, int]:
    with _lock:
        return dict(_counters)


def queue_stats(db: Session) -> Dict[str, Any]:
    depth = (
        db.scalar(select(func.count()).select_from(ProcessingJob).where(ProcessingJob.status == "queued"))
        or 0
    )
    processing = (
        db.scalar(select(func.count()).select_from(ProcessingJob).where(ProcessingJob.status == "processing"))
        or 0
    )
    failed = (
        db.scalar(select(func.count()).select_from(ProcessingJob).where(ProcessingJob.status == "failed"))
        or 0
    )
    oldest = db.scalar(
        select(func.min(ProcessingJob.created_at)).where(ProcessingJob.status == "queued")
    )
    oldest_age_seconds = None
    if oldest is not None:
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=timezone.utc)
        oldest_age_seconds = max(0.0, (datetime.now(timezone.utc) - oldest).total_seconds())

    return {
        "queue_depth": depth,
        "processing": processing,
        "failed": failed,
        "oldest_queued_age_seconds": oldest_age_seconds,
    }


def snapshot(db: Session) -> Dict[str, Any]:
    return {
        "uptime_seconds": round(time.time() - _started_at, 1),
        "counters": get_counters(),
        "queue": queue_stats(db),
        "cache": retrieval_cache.stats(),
    }
