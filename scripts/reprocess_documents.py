"""Re-queue documents for extraction + indexing after an extractor upgrade (operator tool).

Usage (from backend/ with the venv active):
    python ../scripts/reprocess_documents.py                 # every document
    python ../scripts/reprocess_documents.py --workspace ID  # one client workspace
    python ../scripts/reprocess_documents.py --status failed # only failed documents

Jobs go through the normal queue, so the worker applies the same state machine, attempt
budget and index-revision bump as a fresh upload. Documents already queued or processing are
left alone.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.services import jobs as job_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workspace", help="client workspace id")
    parser.add_argument("--status", help="only documents with this status (ready|failed)")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        q = select(Document)
        if args.workspace:
            q = q.where(Document.client_workspace_id == args.workspace)
        if args.status:
            q = q.where(Document.status == args.status)
        requeued = skipped = 0
        for doc in db.scalars(q).all():
            job = job_service.get_latest_job(db, doc.id)
            if job and job.status in ("queued", "processing"):
                skipped += 1
                continue
            if job is None:
                job_service.enqueue(db, doc)
            else:
                job.status = "failed"  # route through the user retry path (fresh attempt budget)
                job_service.retry_job(db, job)
            doc.status = "queued"
            db.commit()
            requeued += 1
            print(f"queued {doc.original_filename} ({doc.id})")
        print(f"requeued={requeued} skipped_in_flight={skipped}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
