# M06 — Testing and Security

## 1. What was built

- An automated pytest suite of 29 tests against a real PostgreSQL test database.
- A live end-to-end smoke harness (`scripts/smoke_test.py`, 53 checks) run against the running API, worker and seeded fixtures.
- A synthetic unfamiliar invoice generator (`scripts/make_synthetic_invoice.py`).
- Evaluation docs.
- A security review with fixes: secrets, tenancy, error leakage, production configuration guards, a Docker build context and an operator-only metrics endpoint.

## 2. Why it was required

The brief requires at least six repeatable evaluation checks plus a limitation. Tenancy and reliability are graded, so they need negative tests, not only happy paths. Claims in the submission must come from executed tests.

## 3. How it works (simple)

`pytest` builds the schema in a separate database and tests each component with synthetic data, so no fixture answers appear in unit tests. The smoke script logs in as the seeded demo users and asks the brief's questions. It also tries cross-tenant access, uploads duplicates and broken files, injects a failure, retries, and writes every result to `evaluation/evidence/smoke_results.json`.

## 4. Technologies used

pytest, the FastAPI `TestClient`, httpx (smoke test), `threading.Barrier` (race test), ripgrep (secret and fixture-string scans).

## 5. Important terminology

- **Negative test:** asserts that an action is refused (for example cross-firm access returns 403).
- **Evidence file:** machine-written results with timestamps; docs quote these, not memory.

## 6. Files and modules involved

- Tests: `backend/tests/` (`test_authz.py`, `test_dedup.py`, `test_jobs.py`, `test_invoices.py`, `test_invoice_layouts.py`, `test_retrieval.py`, `test_structured_answers.py`, `conftest.py`).
- Scripts: `scripts/smoke_test.py`, `scripts/make_synthetic_invoice.py`.
- Evaluation: `evaluation/{EVALUATION,TEST_RESULTS,LIMITATIONS,DEMO_WALKTHROUGH}.md`.
- Security-relevant files touched in this milestone: `backend/app/core/config.py`, `backend/app/api/health.py`, `backend/app/api/documents.py`, `backend/app/services/documents.py`, `backend/app/workers/processor.py`, `docker-compose.yml`, `.dockerignore`, `scripts/seed_demo.py`.

## 7. Important functions and classes

- `conftest.db_engine` drops and recreates the schema in `TEST_DATABASE_URL`. DB tests skip if that variable is unset, so remember to set it (see `evaluation/TEST_RESULTS.md`).
- `smoke_test.check(name, ok, detail)` records a PASS/FAIL row; the exit code is non-zero if any check fails.
- `Settings._require_real_secret_outside_development` refuses to start outside development unless `SESSION_SECRET` is at least 32 characters and not the default.

## 8. Execution flow

```text
cd backend; $env:TEST_DATABASE_URL="postgresql+psycopg://…/practicedesk_test"; pytest -q
python scripts/smoke_test.py     # needs API on :8000, worker, seeded demo data and fixtures
```

## 9. Relevant algorithms

The race test holds both uploads at a barrier after the duplicate check, which forces the unique-index collision path deterministically.

## 10. Database interactions

Tests use a separate `practicedesk_test` database. The smoke test uses the dev database and creates throwaway uploads, such as the corrupted file and the `.txt` file.

## 11. API interactions

The smoke test exercises auth, documents, extraction, export, preview, citations, chat (nested and one-shot), retry, fail-inject and metrics.

## 12. Security considerations

The review found and fixed the following.

| Issue | Fix |
|---|---|
| `docker-compose.yml` set `APP_ENV`, but the app reads `ENV`, so compose ran in development mode (failure injection open to signed-in users, insecure cookie flag) | Compose now passes `ENV=production` and requires `SESSION_SECRET` |
| Production could boot with the default `SESSION_SECRET` | Startup validation rejects a default or short secret outside development |
| No `.dockerignore`: the image would copy `backend/.venv`, storage and `.env` | `.dockerignore` excludes secrets, venvs, storage, fixtures and logs |
| `/api/metrics` was anonymous and showed counts across all firms | Requires login, plus `X-Metrics-Token` outside development |
| Client users could `DELETE` documents | Firm staff only |
| Delete didn't invalidate cached answers | Delete bumps the index revision |
| Worker and upload errors exposed absolute server paths and exception text | Sanitised messages; full trace only in logs |
| Seed script had a hardcoded fallback demo password | Uses `DEMO_PASSWORD` or generates a random one and prints it once |
| bcrypt silently truncated passwords over 72 bytes | Registration rejects them |
| A tsquery syntax error could poison the transaction | The FTS query runs in a savepoint |
| A configuration error printed every loaded `.env` value (including the demo password) in the pydantic error | `hide_input_in_errors=True` on `Settings` |

Scans performed:

- Pattern scan for API keys, private keys and password literals outside `.env`: no matches.
- Fixture names, invoice numbers and answers searched in `backend/app` and `frontend/src`: none found. The one placeholder that used a fixture client name was replaced.
- `.gitignore` excludes `.env`, storage, fixtures, the assignment PDF and ZIP, and UI screenshots of fixtures.

## 13. Alternatives considered

Playwright browser tests in CI; property-based tests for the parser.

## 14. Why the implemented approach was selected

The API-level smoke test covers the brief's scenarios end to end on real fixtures in about 5 seconds and produces an evidence file. Unit tests use synthetic layouts, so they test behaviour rather than memorised answers.

## 15. Tests executed and observed results

Final run on 2026-12-17:

- `pytest -v`: **29 passed**.
- `scripts/smoke_test.py`: **53/53 passed**.
- `npm run build` (TypeScript check plus Vite build): passed.
- Manual browser pass: see M05.

## 16. Bugs encountered and actual fixes

- The smoke test's cache check assumed a cold cache. It failed on a rerun (HIT→HIT), so it now requires only that the second request is a HIT; invalidation is proven separately by the MISS after reindexing.
- `pytest` showed 14 skips when `TEST_DATABASE_URL` was unset. This is documented, and all reported results come from runs with it set.
- Plus every fix in the table above, each found during this review.

## 17. Limitations

- No automated browser suite or load test.
- Docker image not built locally (Docker is not installed on this machine).
- The local PostgreSQL server still uses `trust` authentication on localhost from setup; a `scram-sha-256` backup exists to restore.

## 18. Likely interview questions

**How do you know tenancy holds for routes you didn't think of?**
Every client-scoped route goes through `require_client_access` with IDs taken from the stored row. The smoke test probes nine distinct cross-firm routes plus same-firm unassigned and client-user cases. Row-level security is the production backstop (`HLD/03_production_scale.md`).

**Why synthetic data in unit tests?**
To test that the parser and answers generalise. Fixture-specific expectations live only in `scripts/smoke_test.py` and `evaluation/`, as the brief allows.
