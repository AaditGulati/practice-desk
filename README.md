# Practice Desk

Document intelligence for accounting practices — UBI SDE take-home assignment.

Independent firms sign up, create client workspaces, upload PDF/PNG/JPEG paperwork, inspect extraction with source anchors, and ask evidence-backed questions with citations. Cross-firm and client-level authorization is enforced on the server.

## Implemented capabilities

- Multi-tenant auth (register/login/sessions), firms, client workspaces, role assignments  
- Async upload → PostgreSQL job queue → worker (extract → index → Ready)  
- Native PDF text, table extraction, Tesseract OCR, reconciliation warnings  
- Workspace FTS retrieval, honest no-answer, citation viewer, repeat-query cache  
- Extraction inspector + JSON export  
- Docker Compose deployment layout (API + worker + Postgres)

## Stack

| Layer | Choice |
|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind |
| Backend | FastAPI + SQLAlchemy 2 + Alembic |
| DB / queue / search | PostgreSQL 16 |
| PDF / OCR | PyMuPDF, pdfplumber, Tesseract |
| Tests | Pytest |

## Architecture

See [HLD/](HLD/) and [LLD/](LLD/). High-level: SPA → FastAPI (AuthZ) → Postgres + private file storage; separate worker claims jobs with `FOR UPDATE SKIP LOCKED`.

## Local setup

### Prerequisites

- Python 3.10+  
- Node 20+  
- PostgreSQL 16  
- Tesseract OCR (`tesseract` on `PATH`, or set `TESSERACT_CMD`)

### 1. Environment

```bash
cp .env.example .env
# Edit DATABASE_URL, SESSION_SECRET, STORAGE_DIR, TESSERACT_CMD
```

### 2. Database

```bash
createdb practicedesk   # or use docker compose up -d db
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
```

### 3. API + worker

```bash
# terminal 1
cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# terminal 2
cd backend && python -m app.workers.runner
```

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 (proxies `/api` → backend).

### 5. Demo seed + fixtures

Place extracted demo fixtures under `fixtures/` (folders `01_Juniper_Transit`, …). The assignment ZIP is gitignored by default.

```bash
cd backend
python ../scripts/seed_demo.py
python ../scripts/import_fixtures.py --fixtures-dir ../fixtures
# Worker processes Queued → Ready
```

All demo accounts share the password in `DEMO_PASSWORD` (set it in `.env`). If unset, the seed script generates a random one and prints it once.

| Account | Email |
|---|---|
| Firm A owner | `owner_a@demo.practicedesk.local` |
| Juniper accountant | `acct_juniper@demo.practicedesk.local` |
| Meridian accountant | `acct_meridian@demo.practicedesk.local` |
| Juniper client user | `client_juniper@demo.practicedesk.local` |
| Firm B owner | `owner_b@demo.practicedesk.local` |
| Cedar accountant | `acct_cedar@demo.practicedesk.local` |
| Cedar client user | `client_cedar@demo.practicedesk.local` |

### 6. Verification scripts

```bash
# End-to-end checks against the running API (needs seeded demo data + fixtures; writes evaluation/evidence/smoke_results.json)
python scripts/smoke_test.py
# Re-queue documents after an extraction change (skips in-flight jobs)
python scripts/reprocess_documents.py --status ready
```

## Testing

```bash
cd backend
set TEST_DATABASE_URL=postgresql+psycopg://practicedesk:practicedesk@127.0.0.1:5432/practicedesk_test
createdb practicedesk_test
pytest -q
```

Evaluation notes: [evaluation/EVALUATION.md](evaluation/EVALUATION.md).

## API / design docs

- [LLD/02_api_contracts.md](LLD/02_api_contracts.md)  
- [HLD/](HLD/) · [LLD/](LLD/)  
- Milestone learning notes: [docs/milestones/](docs/milestones/)

## Docker

```bash
# .env must define SESSION_SECRET (32+ random characters); compose refuses to start without it
docker compose up --build
```

Serves API + worker + Postgres. Built SPA is served from the API image when present.

## Known limitations

- Handwriting / scanned GSTIN tokens can be OCR-garbled (e.g. `O`/`0`); uncertain regions are flagged; answers cite raw evidence.  
- Prototype uses a single worker FIFO queue; production fairness is described in HLD.  
- Optional LLM (`OPENAI_API_KEY`) improves phrasing; extractive fallback works without it.  
- Live public deploy and public GitHub publish require candidate credentials (see submission checklist).

## AI / tooling disclosure

Development used Cursor agent assistance for scaffolding, extraction/retrieval implementation, tests, and documentation. Fixture expected values were established by inspecting the supplied files and are **not** hardcoded into extraction or answer rules. Libraries: FastAPI, SQLAlchemy, Alembic, PyMuPDF, pdfplumber, Pillow, pytesseract/Tesseract, React, Vite, Tailwind, PostgreSQL.

## Live demo

**Repository:** https://github.com/AaditGulati/practice-desk

**Deployed URL:** https://practice-desk-eftb.onrender.com · health: https://practice-desk-eftb.onrender.com/api/health

### Demo credentials (seeded on first boot)

Password for every demo account: `PracticeDesk-Demo-2026`

| Role | Email |
|---|---|
| Firm A owner | `owner_a@demo.practicedesk.local` |
| Juniper accountant | `acct_juniper@demo.practicedesk.local` |
| Meridian accountant | `acct_meridian@demo.practicedesk.local` |
| Juniper client user | `client_juniper@demo.practicedesk.local` |
| Firm B owner | `owner_b@demo.practicedesk.local` |
| Cedar accountant | `acct_cedar@demo.practicedesk.local` |
| Cedar client user | `client_cedar@demo.practicedesk.local` |

Hiring fixtures are **not** preloaded (redistribution permission unclear). After login, create or open a client and upload PDFs/PNGs from the assignment ZIP; processing usually finishes in a few seconds. Free Render instances sleep after ~15 minutes idle — the first request after sleep can take about a minute.

### Free deploy (Neon Postgres + Render)

1. Create a free Neon project at https://console.neon.tech → **Connection Details** → copy the `postgresql://…` URI (prefer the host that contains `-pooler`).
2. Open https://dashboard.render.com/blueprints → **New Blueprint Instance** → connect the `AaditGulati/practice-desk` repo → select `render.yaml`.
3. When prompted for `DATABASE_URL`, paste the Neon URI (the app rewrites it to the `psycopg` driver automatically).
4. Deploy. First build is several minutes. Confirm `GET /api/health` returns `{"status":"ok"}`, then open the service URL and log in with the credentials above.

Local UI: http://127.0.0.1:5173 · API: http://127.0.0.1:8000/api/health
