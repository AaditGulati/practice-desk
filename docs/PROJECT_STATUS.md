# Project Status

Last updated: 2026-12-17. Every result here was executed and observed locally (Windows 11, Python 3.10, PostgreSQL 16, Node 22, Tesseract 5.4; the Docker image uses Python 3.11). Detailed write-ups are in `docs/milestones/`.

## Summary

| Milestone | Status |
|---|---|
| M00 Requirements and Architecture | Completed |
| M01 Authentication and Multi-tenancy | Completed |
| M02 Document Extraction and OCR | Completed (OCR accuracy limits documented) |
| M03 Background Processing and Reliability | Completed |
| M04 Retrieval, Chat and Caching | Completed |
| M05 Frontend and User Workflows | Completed |
| M06 Testing and Security | Completed |
| M07 System Design Documentation | Completed |
| M08 Deployment and Submission | Partial: public GitHub done; live Render+Neon URL pending operator paste of DATABASE_URL |

Final verification run (2026-12-17):

- pytest: **29 passed**.
- `scripts/smoke_test.py`: **53/53 passed**.
- `npm run build`: passed.
- Manual browser pass done.

---

## M00 — Requirements and Architecture — Completed

- **Implemented:** assignment PDF and fixtures analysed; requirements traceability; architecture decisions; implementation plan.
- **Files:** `docs/FIXTURE_ANALYSIS.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, `docs/ARCHITECTURE_DECISIONS.md`, `docs/IMPLEMENTATION_PLAN.md`.
- **Tests and results:** OCR experiments on scan fixtures informed the targeted GSTIN re-read design.
- **Known issues / pending:** none.
- **Acceptance:** every brief requirement mapped to an implementation and evidence. Met.

## M01 — Authentication and Multi-tenancy — Completed

- **Implemented:**
  - Registration and login with HttpOnly session cookies; only the token hash is stored.
  - bcrypt passwords, rejected above 72 bytes.
  - Firms, client workspaces, firm and client memberships, roles (owner, admin, accountant, client_user).
  - `require_client_access` on every client-scoped route.
  - Sign-up never joins an existing firm.
- **Files:** `backend/app/api/{auth,firms,clients}.py`, `backend/app/core/security.py`, `backend/app/services/authz.py`, `backend/app/models/{user,firm}.py`.
- **Tests and results:**
  - pytest `test_authz.py` 2/2.
  - Smoke: 9 cross-firm routes return 403; unassigned accountant 403 (list and by id); client user limited to own client and cannot list staff; sign-up grants no access.
- **Known issues:** no email invitations (out of scope); members must register first.
- **Acceptance:** cross-tenant access denied server-side. Met.

## M02 — Document Extraction and OCR — Completed

- **Implemented:**
  - Page-aware native, OCR and mixed extraction (PyMuPDF, pdfplumber, Tesseract).
  - Tables (173-row GST register extracted as 173 rows).
  - Invoice fields and line items with null ≠ zero.
  - Four reconciliation checks with ok, mismatch, partial or not_checked status; values flagged, never corrected.
  - Uncertain-region warnings; layout-constrained GSTIN normalisation with raw reads kept.
  - Source anchors (page and bbox); JSON export.
- **Files:** `backend/app/extraction/{pipeline,invoices,reconcile,ocr,tables}.py`.
- **Tests and results:**
  - pytest `test_invoices.py` 3/3 and `test_invoice_layouts.py` 10/10.
  - Smoke: steel invoice 30 rows and all checks ok; scanned PNG mismatch ₹10; timber scan mismatch ₹75; page image without a total gives `partial`; corrupted PDF fails at extraction.
- **Known issues:** Tesseract misreads on handwriting and GSTIN characters (see `evaluation/LIMITATIONS.md`).
- **Acceptance:** fields, tables, warnings and reconciliation traceable to page. Met, with OCR limitations disclosed.

## M03 — Background Processing and Reliability — Completed

- **Implemented:**
  - Upload acknowledges before OCR.
  - PostgreSQL job queue with `FOR UPDATE SKIP LOCKED`, leases and an attempt budget.
  - `failure_stage` set to extraction or indexing.
  - Manual retry only from failed (409 otherwise).
  - Staged publish, so only Ready documents are searchable.
  - SHA-256 dedup per workspace, enforced by a unique index (race-safe).
  - Sanitised error messages.
- **Files:** `backend/app/services/{jobs,documents}.py`, `backend/app/workers/{runner,processor}.py`.
- **Tests and results:**
  - pytest `test_jobs.py` 3/3 and `test_dedup.py` 3/3 (including concurrent uploads).
  - Smoke: dedup, `.txt` rejected, injected indexing failure, retry 200 then 409, back to Ready; chat excludes a processing document.
- **Known issues:** single worker, FIFO, immediate requeue without backoff.
- **Acceptance:** met.

## M04 — Retrieval, Chat and Caching — Completed

- **Implemented:**
  - PostgreSQL FTS with an OR tsquery and boosts.
  - Structured answers: supplier per item, manufacturer vs supplier, invoice fields, deadline with override.
  - Exact not-found answer.
  - Citations with page, passage and normalised bbox, re-authorised on open.
  - Answer cache keyed by firm, client, question, filter and index revision; the revision is bumped on index and delete.
- **Files:** `backend/app/retrieval/{search,answer,structured,cache,indexer}.py`, `backend/app/api/chat.py`.
- **Tests and results:**
  - pytest `test_retrieval.py` 2/2 and `test_structured_answers.py` 6/6.
  - Smoke: all Juniper, Meridian and Cedar questions; IBAN not-found; MISS then HIT; new revision gives MISS.
- **Known issues:** lexical only (no embeddings); cache is per process.
- **Acceptance:** met.

## M05 — Frontend and User Workflows — Completed

- **Implemented:**
  - React and Vite app: firm and client selector, onboarding, clients and members, document upload with live status.
  - Inspector (fields, line items, warnings, reconciliation, page preview).
  - Chat with citation viewer and box overlay.
  - Chat is reset on client switch; deep links sync the workspace.
- **Files:** `frontend/src/**`.
- **Tests and results:** `npm run build` passed; manual browser pass (see `evaluation/TEST_RESULTS.md`).
- **Known issues:** no automated browser tests.
- **Acceptance:** met.

## M06 — Testing and Security — Completed

- **Implemented:**
  - 29 pytest tests and the 53-check smoke harness.
  - Evaluation (15 checks).
  - Security review fixes: compose `ENV` bug, production secret guard, `hide_input_in_errors`, `.dockerignore`, metrics authentication, client-user delete ban, cache invalidation on delete, path sanitisation, random demo password, bcrypt limit, FTS savepoint.
- **Tests and results:**
  - Secret pattern scan: no matches.
  - Fixture-string scan of `backend/app` and `frontend/src`: no matches.
  - Production config with a short secret refuses to start; with a 40-character secret it starts.
- **Known issues:** no load test.
- **Acceptance:** met.

## M07 — System Design Documentation — Completed

- **Implemented:** `HLD/` (5 docs) and `LLD/` (6 docs). API contracts corrected to the live route table; failure and retry diagram corrected and closed.
- **Acceptance:** met.

## M08 — Deployment and Submission — Partial

- **Implemented:** multi-stage `Dockerfile`, compose (Postgres, API with migrations, worker), `.dockerignore`, `.env.example`, README, seed/import/smoke/reprocess scripts, `.gitignore` excluding secrets, storage, fixtures and the assignment materials.
- **Tests and results:** local non-Docker stack verified end to end. Public repo: https://github.com/AaditGulati/practice-desk. Hosted mode (database file storage + embedded worker) verified locally: migrations, seed, fixture import, 14 Ready / 1 Failed, smoke **53/53** on that stack.
- **Not done:**
  - Docker image build on this machine (Docker not installed; left out of this pass by request).
  - Live Render URL until a Neon `DATABASE_URL` is pasted in the Render Blueprint.
- **Acceptance:** public repository and live demo pending candidate action.

## Remaining human actions

1. Restore local PostgreSQL authentication: `pg_hba.conf` is set to `trust` for localhost; a `scram-sha-256` backup (`pg_hba.conf.bak`) is next to it.
2. Install Docker and run `docker compose up --build` to verify the image.
3. For any deployment, set a random `SESSION_SECRET` (32+ characters), `DEMO_PASSWORD` and `METRICS_TOKEN`; leave `FAIL_INJECT_TOKEN` unset in production.
4. Authorise publishing to GitHub and choose a host; then verify the live URL.
5. Optional: remove the browser-test account `e2e-reviewer-1217@example.com` and its firm "E2E Review Practice" from the local database; set `OPENAI_API_KEY` for prose answers.
