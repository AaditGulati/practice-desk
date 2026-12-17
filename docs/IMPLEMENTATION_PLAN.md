# Implementation Plan

## Stack (locked intent)

| Layer | Choice |
|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind |
| UI direction | Premium utilitarian minimalism (`.agents/skills/minimalist-ui`) — neutral accounting SaaS, not marketing landing |
| Backend | FastAPI + SQLAlchemy 2 + Alembic |
| DB | PostgreSQL 16 |
| Jobs | PG-backed queue + `python -m app.workers.runner` |
| PDF | PyMuPDF + pdfplumber |
| OCR | Tesseract via pytesseract + Pillow (+ OpenCV if available) |
| Search | PostgreSQL FTS + exact/identifier boosts |
| Tests | Pytest (+ Playwright when browser available) |
| Deploy | Docker Compose (api, worker, db); single-origin SPA |

## Limits (documented)

| Limit | Value |
|---|---|
| Max file size | 25 MB |
| Max pages | 50 |
| Max PDFs per workspace | 50 |
| Max image dimension (long edge) | 8000 px |
| OCR render DPI | 200 |
| Job max attempts | 3 |
| Job lease | 10 minutes |
| Retrieval cache entries | 256 / process |
| Cache TTL | 1 hour (also invalidated by index revision) |

## Milestone order

0. Analysis + ADRs + OCR smoke on timber PNG  
1. Auth, firms, clients, AuthZ, schema  
2. Upload + extraction + inspector  
3. Worker, dedup, retry, metrics  
4. Index, retrieval, chat, cache  
5. Frontend workflows  
6. Seed, tests, evaluation  
7. HLD / LLD  
8. Docker, README, deploy prep  

## Authorization algorithm (summary)

1. Authenticate session → `user`.  
2. Resolve resource → firm_id, client_workspace_id.  
3. Require `FirmMembership` for firm.  
4. If client-scoped: require `ClientMembership` (or firm admin with explicit assignment policy: admins may manage all firm clients; accountants only assigned).  
5. Deny by default (404 for cross-tenant to avoid existence leaks where appropriate, or 403 consistently — implement **403** with no body leakage of other tenants’ names).

## Job state machine

```
Queued → Processing → Ready
                   → Failed
Failed → Queued (manual/auto retry if attempts < max)
```

Stages: `validate` → `extract` → `index` → `publish`.

## Retrieval plan

1. Authorize workspace.  
2. Filter Ready documents (optional single doc).  
3. Rank: FTS rank + exact GSTIN/invoice boosts + phrase boosts.  
4. Expand parent section context.  
5. Cache ranked evidence key = firm|client|norm_q|doc_filter|index_rev|retriever_ver.  
6. Generate answer from evidence only; validate citations.

## Local run sketch

```bash
docker compose up -d db   # or local Postgres
cd backend && alembic upgrade head
python -m app.workers.runner &
uvicorn app.main:app --reload
cd frontend && npm run dev
python scripts/seed_demo.py
python scripts/import_fixtures.py
```
