# System Overview

## Problem statement

Accounting practices need a self-serve workspace to upload client paperwork, extract structured evidence, and ask questions that cite original pages — without mixing firms or clients, and without stalling search while new files OCR.

## Functional requirements (summary)

- Multi-tenant firms, memberships, client workspaces, role-based access  
- Async document ingestion (PDF/PNG/JPEG) with inspectable extraction  
- Persistent background jobs with retry and deduplication  
- Evidence-backed chat with citations and honest no-answer behaviour  
- Repeat-query reuse scoped to firm/client/index revision  

## Non-functional requirements

- Cross-firm and client-level isolation (compulsory)  
- Upload acknowledgement without waiting for OCR  
- CPU-only baseline (no paid GPU)  
- Reproducible local/Docker setup  

## Major components

| Component | Responsibility |
|---|---|
| React SPA | Auth UI, firm/client context, upload, inspector, chat |
| FastAPI API | AuthN/AuthZ, uploads, queries, exports |
| PostgreSQL | OLTP, job queue, FTS index |
| Worker | Claim jobs, extract, index, publish Ready |
| File storage | Private original bytes + page renders |
| Retrieval cache | Bounded in-process evidence cache |

## Technology choices

See `docs/ARCHITECTURE_DECISIONS.md`. Prototype uses FastAPI + React + PostgreSQL + Tesseract; optional OpenAI for answer phrasing only.
