# M07 — System Design Documentation

## 1. What was built

The `HLD/` set (system overview, architecture diagram, production scale, scaling and fairness, monitoring, storage and cost) and the `LLD/` set (database, API contracts, access control, jobs and dedup, extraction and retrieval, sequence diagrams for upload, chat with citations, and failure/retry).

## 2. Why it was required

The brief asks for HLD and LLD covering scale assumptions, fairness between firms, monitoring, storage, cost, and the required sequence diagrams.

## 3. How it works (simple)

The HLD explains what runs where and how it would grow. The LLD lists the tables, routes, authorization rules and step-by-step flows that the code implements.

## 4. Technologies used

Markdown and Mermaid diagrams.

## 5. Important terminology

- **Per-firm fairness:** no single firm's upload burst starves other firms' processing (designed as round-robin claiming by firm).
- **Staged publish:** chunks and the Ready status are committed together.

## 6. Files and modules involved

`HLD/01_system_overview.md` … `HLD/05_monitoring_storage_cost.md`; `LLD/01_database.md` … `LLD/06_sequence_diagrams.md`.

## 7. Important functions and classes

The LLD references `authz.require_client_access`, `jobs.claim_next`, `jobs.retry_job`, `documents.upload_document`, `indexer.index_document`, `search.search_workspace` and `answer.answer_question`.

## 8. Execution flow

Documented as sequence diagrams in `LLD/06_sequence_diagrams.md`.

## 9. Relevant algorithms

SKIP LOCKED leasing, content-hash dedup, revision-keyed cache invalidation, FTS ranking with boosts.

## 10. Database interactions

`LLD/01_database.md` lists tables, keys and unique constraints (`uq_doc_workspace_sha256`, `uq_firm_membership`, `uq_client_membership`, `uq_workspace_index_rev`).

## 11. API interactions

`LLD/02_api_contracts.md` was updated in this round to match the live route table: `/download`, `/export`, `/pages/{n}/preview`, retry returning 409, upload `{documents, errors}`, citation `bbox` normalisation, and metrics authentication.

## 12. Security considerations

`LLD/03_access_control.md` contains the role matrix. The HLD covers secrets management, private object storage and row-level security as defence in depth.

## 13. Alternatives considered

Recorded in `docs/ARCHITECTURE_DECISIONS.md`.

## 14. Why the implemented approach was selected

The docs describe the system as built, with production changes marked as such, so a reviewer can check claims against the code.

## 15. Tests executed and observed results

Docs reviewed against the code and route table (`app.routes`) on 2026-12-17. The sequence diagram for failure and retry was missing its closing fence; that is fixed.

## 16. Bugs encountered and actual fixes

- Stale route names in the API contracts (`/file`, `/export.json`, `/pages/{n}/image`) were corrected.
- An unclosed Mermaid block in `LLD/06_sequence_diagrams.md` was fixed.

## 17. Limitations

The scale numbers in the HLD are estimates; nothing was load-tested.

## 18. Likely interview questions

**How would you scale to 1,000 firms?**
Separate API and worker autoscaling. Object storage for originals and previews. Per-firm queue fairness with concurrency caps. A shared Redis cache keyed by the same revision. Read replicas for search. pgvector or an external search engine when lexical recall becomes the bottleneck. See `HLD/03` and `HLD/04`.
