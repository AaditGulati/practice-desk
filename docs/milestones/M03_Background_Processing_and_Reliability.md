# M03 — Background Processing and Reliability

## 1. What was built

Asynchronous upload with a persistent PostgreSQL job queue: a status machine (Queued → Processing → Ready / Failed), leases with expiry recovery, bounded automatic retries, idempotent manual retry, workspace-scoped SHA-256 deduplication (race-safe), recorded failure stages, a test-only failure injector, and queue metrics.

## 2. Why it was required

The upload must be acknowledged before OCR finishes. A broken file must not block others. Ready documents must stay searchable while new ones process. Identical bytes must not create duplicate searchable records. Retries must not duplicate output. Failures must say whether extraction or indexing failed.

## 3. How it works (simple)

The upload request validates the file, stores it, and inserts a document and a job row, then returns. A separate worker process repeatedly claims the oldest queued job, processes it, and marks it Ready or Failed. If a worker dies, its lease expires and the job is re-queued. Uploading the same bytes again returns the existing document.

## 4. Technologies used

PostgreSQL `FOR UPDATE SKIP LOCKED`, SQLAlchemy, a Python worker loop (`python -m app.workers.runner`), and a unique index on `(client_workspace_id, content_sha256)`.

## 5. Important terminology

- **Lease:** `lease_owner` + `lease_expires_at`; a job whose lease lapses is re-queued by `reclaim_expired_leases`.
- **Attempt budget:** `JOB_MAX_ATTEMPTS` (3) automatic attempts. A manual retry starts a fresh budget.
- **Failure stage:** `extraction` or `indexing`, stored on the job and shown in the UI.

## 6. Files and modules involved

- `backend/app/services/jobs.py`, `backend/app/services/documents.py`, `backend/app/services/storage.py`.
- `backend/app/workers/runner.py` and `backend/app/workers/processor.py`.
- `backend/app/api/documents.py`, `backend/app/api/admin_test.py`, `backend/app/services/metrics.py`.
- `scripts/reprocess_documents.py`.

## 7. Important functions and classes

- `jobs.claim_next` claims one job:

```python
# backend/app/services/jobs.py
SELECT id FROM processing_jobs
WHERE status = 'queued' AND attempt_count < :max_attempts
ORDER BY created_at ASC
FOR UPDATE SKIP LOCKED
LIMIT 1
```

- `jobs.fail(job, error, failure_stage)` re-queues while attempts remain and marks the job failed once the budget is used.
- `jobs.retry_job` raises `ValueError` when the job is queued, processing or not failed; the API maps that to 409.
- `documents.upload_document` validates the file, hashes it, and returns the existing document for identical bytes; a failed duplicate is re-queued. On an `IntegrityError` (a concurrent identical upload won the unique index) it rolls back, deletes its stored copy and returns the winner as a dedup.
- `processor.process_job` runs extract, then index, then complete; on an exception it records the stage and a sanitised message.

## 8. Execution flow

`POST …/documents` → `upload_batch` (per-file errors don't abort the batch) → 200 with `{documents, errors}` → worker `claim_next` → `process_job` → `complete` (status `ready` in the same commit that published chunks and bumped the index revision) or `fail`.

## 9. Relevant algorithms

SKIP LOCKED claiming (no double processing across workers); lease expiry recovery; content-addressed deduplication; deleting all prior extraction rows before re-extracting, which makes a retry produce exactly one copy of the output.

## 10. Database interactions

`documents` (status, sha256, storage_key), `processing_jobs` (status, stage, attempt_count, lease fields, last_error, failure_stage), and the unique constraint `uq_doc_workspace_sha256`.

## 11. API interactions

- `POST /api/firms/{f}/clients/{c}/documents` (multipart field `files`).
- `GET /api/documents/{id}` returns status, stage, failure_stage, error_message and attempts.
- `GET /api/documents/{id}/job`.
- `POST /api/documents/{id}/retry` returns 200, or 409 when the document is not failed.
- `DELETE /api/documents/{id}` (firm staff only; bumps the index revision).
- `POST /api/admin/test/fail-inject`.
- `GET /api/metrics`.

## 12. Security considerations

- Failure injection requires an authenticated user with access to the document's workspace, plus either development mode or a matching `X-Fail-Inject-Token`. It is never open to anonymous callers.
- `/api/metrics` requires login, and outside development it also requires `X-Metrics-Token`, because its counts span every firm.
- Error text shown to users has paths removed.

## 13. Alternatives considered

Celery + Redis; FastAPI `BackgroundTasks` (lost on restart); one queue per firm.

## 14. Why the implemented approach was selected

Jobs survive restarts, share transactions with the document rows, and need no extra infrastructure. FIFO with SKIP LOCKED is enough at take-home scale; per-firm fairness is designed in `HLD/04_scaling_and_fairness.md`.

## 15. Tests executed and observed results

- `tests/test_jobs.py` (3 tests) passes: claim/complete/fail, manual retry only for failed jobs with a budget reset, and lease expiry re-queueing.
- `tests/test_dedup.py` (3 tests) passes: duplicate returns existing; **concurrent identical uploads create one document and one stored file**; delete removes the document and bumps the workspace revision.
- The smoke test passes all of the following:
  - duplicate upload is deduplicated;
  - `.txt` is rejected per file;
  - a corrupted PDF fails at the `extraction` stage;
  - an injected `indexing` failure is recorded;
  - retry is accepted, and an immediate second retry returns 409;
  - chat works while a document is processing and excludes it;
  - the retried document returns to Ready.

## 16. Bugs encountered and actual fixes

- Damaged PDFs were rejected at upload, so the "fails without blocking others" path never ran. `_count_pages` now returns None, the file is accepted, and the worker fails it at the extraction stage.
- Failure injection set the attempts to the maximum, which made a later manual retry unclaimable. `retry_job` now resets `attempt_count`.
- Repeated retry clicks could queue duplicate work. Retry is now allowed only from failed, with 409 otherwise.
- A concurrent identical upload hit the unique index, surfaced as a generic error and left an orphaned file. It is now handled as a dedup (and tested).
- Worker error messages included absolute storage paths. They are now sanitised.

## 17. Limitations

One worker process locally; FIFO ordering (no per-firm fairness yet); no heartbeat thread during very long OCR (the lease is 600 s).

## 18. Likely interview questions

**Two workers poll at the same time. Can both process one job?**
No. `FOR UPDATE SKIP LOCKED` makes the second worker skip the locked row, and the claim commits status `processing` with a lease.

**A worker crashes mid-OCR. What happens?**
The lease expires, `reclaim_expired_leases` re-queues the job, and the retry deletes partial rows before re-extracting.

**Same file uploaded twice at the same instant?**
Both pass the existence check. The unique index lets one insert win, and the loser catches `IntegrityError`, removes its file and returns the winner. `test_concurrent_identical_uploads_create_one_document` forces this race with a thread barrier.
