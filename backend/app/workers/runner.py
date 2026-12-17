"""Worker loop: claim → process → repeat."""

from __future__ import annotations

import signal
import sys
import time
import uuid

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import get_logger, setup_logging
from app.services import jobs as job_service
from app.services import metrics
from app.workers.processor import process_job

logger = get_logger(__name__)
settings = get_settings()

_running = True


def _stop(*_args) -> None:
    global _running
    _running = False
    logger.info("Worker shutting down…")


def stop() -> None:
    _stop()


def run_forever(worker_id: str | None = None, install_signal_handlers: bool = True) -> None:
    global _running
    _running = True
    setup_logging()
    wid = worker_id or settings.WORKER_ID or f"worker-{uuid.uuid4().hex[:8]}"
    logger.info("Worker %s starting (poll=%ss)", wid, settings.WORKER_POLL_SECONDS)
    if install_signal_handlers:
        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)

    while _running:
        db = SessionLocal()
        try:
            job = job_service.claim_next(db, worker_id=wid)
            if not job:
                db.close()
                time.sleep(settings.WORKER_POLL_SECONDS)
                continue
            metrics.incr("jobs_claimed")
            logger.info("Claimed job %s document=%s attempt=%s", job.id, job.document_id, job.attempt_count)
            process_job(db, job)
        except Exception:
            logger.exception("Worker loop error")
            metrics.incr("worker_errors")
        finally:
            db.close()
        time.sleep(0.05)


def main() -> None:
    run_forever()


if __name__ == "__main__":
    main()
