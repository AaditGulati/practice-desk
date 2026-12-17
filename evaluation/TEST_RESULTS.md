# Test Results

All results below were executed and observed on 2026-12-17 against the final code.

## Pytest — 29 passed

```powershell
cd backend
$env:TEST_DATABASE_URL="postgresql+psycopg://practicedesk:practicedesk@127.0.0.1:5432/practicedesk_test"
.\.venv\Scripts\python.exe -m pytest -v
```

`29 passed in 5.98s`

| File | Tests | Covers |
|---|---|---|
| `test_authz.py` | 2 | cross-firm denial; accountant limited to assigned clients |
| `test_dedup.py` | 3 | dedup returns the existing document; delete removes files and invalidates the cache; concurrent identical uploads create one row |
| `test_jobs.py` | 3 | claim/complete/fail; manual retry only for failed jobs; lease expiry requeues |
| `test_invoices.py` | 3 | generic fields; mismatch flagged not corrected; missing total is null |
| `test_invoice_layouts.py` | 10 | multi-page, credit note, split OCR columns, split summary pairing (positive and negative), misread quantity, missing total, non-invoice, classification, GSTIN normalisation |
| `test_retrieval.py` | 2 | insufficient evidence gives no answer; cache invalidated by revision bump |
| `test_structured_answers.py` | 6 | supplier per item; manufacturer GSTIN; deadline override; absent terms; role word alone; invoice total from fields |

Without `TEST_DATABASE_URL`, the 14 database tests are skipped, not passed.

## Live smoke — 53/53 passed

`python scripts/smoke_test.py` was run against the API on :8000, the worker, seeded demo data and the fixtures. Per-check details are in `evaluation/evidence/smoke_results.json`; the checks are summarised in `EVALUATION.md`.

## Frontend

`npm run build` (`tsc` plus Vite) passed. The dev server on :5173 returned 200.

## Manual browser pass

Checked in the in-IDE browser:

- documents list with status badges;
- document inspector (fields, line items, warnings, reconciliation `MISMATCH` badge, page preview);
- deep link to a document in another client switches the workspace selector;
- new-user flow: register, create firm, create client, drag-and-drop upload; the PDF went Queued to Ready in about 3 s, and a `.txt` file was rejected with a message.

Typing into chat through browser automation was not performed; chat was verified through the API.

## Not executed

- Docker build and compose (Docker not installed).
- Public deployment.
- Load testing.
