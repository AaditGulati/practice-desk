# Demo Walkthrough

## Start

1. Postgres running; `alembic upgrade head`  
2. `uvicorn app.main:app --port 8000`  
3. `python -m app.workers.runner`  
4. `npm run dev` in `frontend/`  
5. Seed + import fixtures (see README)

All demo accounts use the password printed by `scripts/seed_demo.py` (set `DEMO_PASSWORD` in `.env` to choose it). The Render live demo uses `PracticeDesk-Demo-2026` (see README).

## Scenario A — Extraction

1. Login as `acct_juniper@demo.practicedesk.local`  
2. Select Harbour Ledger / Juniper Transit  
3. Open steel (text) and timber (scan) documents → inspector: fields, tables, warnings, page preview  
4. Export JSON  

## Scenario B — Long document

1. Login as Cedar accountant  
2. Ask claim deadline for delayed temperature-controlled shipment  
3. Open citation → page 13 Schedule C (14 days), not the 30-day general rule  
4. Ask an unsupported IBAN question → honest no-answer  

## Scenario C — Reliability

1. Query a Ready doc while uploading another  
2. Re-upload identical bytes → dedup, no duplicate search hit  
3. Upload corrupted PDF → Failed; other jobs continue  

## Scenario D — Cache

1. Ask a question → `MISS`  
2. Repeat → `HIT`  
3. After a new document becomes Ready, index revision bumps and cache misses  

## Scenario E — Multi-tenancy

1. Two browser sessions: Juniper vs Meridian steel questions → different suppliers  
2. Unassigned client / other firm document URL → 403  
