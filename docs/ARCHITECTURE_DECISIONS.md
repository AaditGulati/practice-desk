# Architecture Decisions

## ADR-001: Monolith with separate worker process

**Decision:** Single FastAPI application + one or more worker processes sharing PostgreSQL.

**Why:** Assignment prioritizes reliability and multi-tenancy over microservice complexity. Shared schema simplifies firm/client authorization. Worker separation satisfies “do not process OCR in the upload request.”

## ADR-002: PostgreSQL as DB, queue, and search

**Decision:** PostgreSQL for OLTP, persistent job queue (`FOR UPDATE SKIP LOCKED`), and full-text search (`tsvector`).

**Why:** Avoid Redis/Celery/vector DB for a 48-hour assignment. `SKIP LOCKED` gives safe concurrent claiming. FTS + exact entity matching is sufficient for fixture questions; local embeddings are optional and only added if they improve measured retrieval.

## ADR-003: Hybrid extraction pipeline

**Decision:** Per-page routing:

1. Native text via PyMuPDF when selectable text density is high.
2. Tables via pdfplumber (with PyMuPDF fallback).
3. OCR via Tesseract (CPU) for image-only pages/images, with orientation detection.
4. Selective handwriting pass on low-confidence / ink-like regions — flag uncertain spans.

**Why:** Fixtures mix digital and scanned pages. One pipeline for all page types with branching is clearer than separate microservices.

## ADR-004: Session cookies (HttpOnly) over bearer tokens in localStorage

**Decision:** Server-side sessions stored hashed in DB; cookie delivery.

**Why:** Reduces XSS token theft risk for a multi-tenant SaaS. Frontend never needs to store secrets.

## ADR-005: Evidence-first answers with optional LLM

**Decision:** Retrieval always runs. Answer generation uses structured evidence assembly; optional LLM only if `OPENAI_API_KEY` (or compatible) is configured. Fallback produces limited evidence-grounded answers without fabrication.

**Why:** No paid account required. Model is never the authorization layer. Citations validated against retrieved chunk IDs.

## ADR-006: Workspace-scoped SHA-256 deduplication

**Decision:** Unique constraint on `(client_workspace_id, content_sha256)`. Identical bytes in another workspace create a separate document.

**Why:** Matches assignment: no cross-workspace merge; same filename with different bytes remains distinct.

## ADR-007: Serve SPA from FastAPI in production image

**Decision:** Build Vite app into `backend/app/static` (or `/app/static`) and serve under same origin.

**Why:** Simplifies CORS, cookies, and free-tier single-service deployment.

## ADR-008: Fixtures not committed to public repo by default

**Decision:** Provide import instructions; keep ZIP/local `fixtures/` gitignored unless redistribution is confirmed allowed.

**Why:** Hiring materials may be proprietary. Demo seed script imports from a local path.

## Alternatives rejected

| Alternative | Rejected because |
|---|---|
| Redis + Celery | Extra infra; PG queue is enough |
| Separate vector DB | Not required; FTS handles GSTIN/clause matching |
| Synchronous OCR in request | Violates reliability weight (25%) |
| Hardcoded fixture answers | Explicitly forbidden; fails unfamiliar docs |
