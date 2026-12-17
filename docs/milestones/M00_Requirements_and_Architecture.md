# M00 — Requirements and Architecture

## 1. What was built

A requirement baseline for the UBI brief (`UBI_SDE_Practice_Desk_Assignment.pdf`, 4 pages), an inspection of every demo fixture, and the architecture the later milestones implement. Outputs: `docs/REQUIREMENTS_TRACEABILITY.md` (R01–R28), `docs/FIXTURE_ANALYSIS.md`, `docs/ARCHITECTURE_DECISIONS.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/PROJECT_STATUS.md`.

## 2. Why it was required

The brief evaluates behaviour on documents the system has never seen and forbids fixture-specific logic. Knowing what the fixtures *test* (buried clauses, distractor manufacturers, a printed total that does not add up, OCR-hostile GSTINs) lets the design target the general behaviour instead of the sample answers.

## 3. How it works (simple)

1. Read the brief and turn every "must" into a numbered requirement with an evidence column.
2. Open each fixture: native text via PyMuPDF, scans rendered and OCR'd with Tesseract.
3. Record what each fixture is testing. Expected answers live only in analysis and evaluation files, never in application code.
4. Pick the smallest architecture that satisfies the reliability and tenancy requirements.

## 4. Technologies used

PyMuPDF (text inspection), Pillow, Tesseract (OCR experiments), Markdown docs.

## 5. Important terminology

- **Firm** — tenant (an accounting practice). **Client workspace** — one client's document boundary inside a firm.
- **Ready** — extracted and indexed; only Ready documents are searchable.
- **Source anchor** — document + page + bounding box (or text anchor) behind every value.
- **Index revision** — per-workspace counter bumped when searchable content changes; part of every cache key.

## 6. Files and modules involved

`docs/*.md` listed above; `docs/milestones/`; `evaluation/` (expected outcomes for repeatable checks).

## 7. Important functions and classes

None (analysis milestone). The data model sketched here became `app/models/{firm,user,document,extraction,chat}.py`.

## 8. Execution flow

Brief → requirement matrix → fixture inspection → risk list → architecture decisions → milestone plan.

## 9. Relevant algorithms

Decided up front: SHA-256 content hashing for dedup; PostgreSQL `FOR UPDATE SKIP LOCKED` job claiming; PostgreSQL full-text search with `ts_rank_cd`; arithmetic reconciliation with a tolerance that flags but never corrects.

## 10. Database interactions

Schema designed here: firms, users, sessions, firm/client memberships, documents, processing_jobs, pages, extracted_fields, tables/rows, warnings, searchable_chunks, workspace_index_revisions, chat sessions/messages/citations.

## 11. API interactions

Resource-scoped URLs (`/api/firms/{firm}/clients/{client}/…`) so authorization can be checked from the path on every call.

## 12. Security considerations

Tenancy is enforced server-side on every resource; uploaded text is untrusted and never treated as instructions; the model is never the authorization layer; hiring materials stay out of the repository (`.gitignore`).

## 13. Alternatives considered

- Redis + Celery versus a PostgreSQL queue.
- A vector database versus PostgreSQL FTS.
- Microservices versus a monolith with a separate worker process.

## 14. Why the implemented approach was selected

One PostgreSQL instance gives transactions across documents, jobs and the index (status becomes Ready in the same commit that publishes chunks), and removes two services from the deployment. FTS handles exact identifiers (GSTINs, invoice numbers) better than embeddings and needs no API key.

## 15. Tests executed and observed results

Fixture inspection results are recorded in `docs/FIXTURE_ANALYSIS.md`. They were later turned into live checks in `scripts/smoke_test.py`; the latest run showed 53/53 passing (see `evaluation/TEST_RESULTS.md`).

## 16. Bugs encountered and actual fixes

The project-local PostgreSQL installer stalled; the cluster was initialised manually and local auth was temporarily set to `trust` to create the app role (a backup with `scram-sha-256` is kept; restoring it is listed as a human action in `docs/PROJECT_STATUS.md`).

## 17. Limitations

Fixture analysis is manual; the traceability matrix is maintained by hand.

## 18. Likely interview questions

**Why not put the expected GSTINs or supplier names into prompts or rules?**
Firms onboard unfamiliar vendors every day. A rule keyed to "Northforge" would pass the demo and fail on a real file. The code reads labels and layout (`app/extraction/invoices.py`) and a scan in `scripts/smoke_test.py` confirms no fixture names appear in `backend/app` or `frontend/src`.

**How did you know the Cedar claim deadline is 14 days and not 30?**
By reading the agreement: the general rule (30 days) appears on page 11, and Schedule C on page 13 sets 14 calendar days for delayed temperature-controlled shipments and states that it overrides the general rule. The service notice records the incident but sets no deadline.

**Why PostgreSQL for the queue?**
A job row and its document change in one transaction; `SKIP LOCKED` lets several workers claim without double-processing; leases recover crashed workers. At the brief's scale this avoids running Redis.
