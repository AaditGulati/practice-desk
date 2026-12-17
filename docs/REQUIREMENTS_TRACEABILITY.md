# Requirements Traceability Matrix

Primary source of truth: `UBI_SDE_Practice_Desk_Assignment.pdf` (4 pages). Status as of 2026-12-17.

- **Verified:** implemented, and an executed test or check observed the behaviour.
- **Implemented:** in the code, but not covered by an automated check.
- **Pending:** not done.

| ID | Official requirement | Implementation | Evidence | Status |
|---|---|---|---|---|
| R01 | Firm tenant isolation; solo practice sign-up | Firms, memberships, registration without auto-join | pytest authz; smoke "sign-up grants no firm access" | Verified |
| R02 | Client workspaces; assign accountants; client users | `client_memberships` with roles | smoke: unassigned accountant 403, client user scope | Verified |
| R03 | Server-side authorization for files, status, extraction, chat, search, exports, citations | `require_client_access` on every resource route | smoke: 9 cross-firm routes return 403 | Verified |
| R04 | Clear active firm/client; no chat reuse across clients | `WorkspaceContext`, chat reset on switch, per-user sessions | manual browser pass | Verified (manual) |
| R05 | PDF/PNG/JPEG; batch; ≤50 PDFs; 24-page agreement | Upload validation and limits | smoke `.txt` rejected; 24-page agreement Ready | Verified |
| R06 | Page-aware native / OCR / mixed extraction | `extraction/pipeline.py` | fixtures Ready; transcription per page | Verified |
| R07 | Tables keep headers, rows, totals; 173-row register | pdfplumber tables | GST register stored as 173 rows | Verified |
| R08 | Handwriting recognised or flagged; no guessing | OCR confidence, `uncertain_ocr` warnings | smoke timber warnings; missing total stays empty | Verified |
| R09 | Invoice fields and line items; null ≠ zero | `extraction/invoices.py` | pytest `test_missing_total_is_null_not_zero`; smoke steel fields | Verified |
| R10 | Reconciliation mismatch reporting | `extraction/reconcile.py` | smoke ₹10 and ₹75 mismatches flagged, values kept | Verified |
| R11 | Traceable source metadata (doc, page, bbox) | Anchors on fields, rows, warnings, citations | smoke citation detail with normalised box | Verified |
| R12 | Extraction inspector and JSON export | API and inspector UI | smoke JSON export and preview; browser pass | Verified |
| R13 | Async upload acknowledgement; persistent jobs; status machine | PostgreSQL queue and worker | pytest jobs; smoke status flow | Verified |
| R14 | Ready documents searchable while new ones process | Staged publish; search only Ready | smoke "chat answers while a document is processing" | Verified |
| R15 | SHA-256 workspace dedup; same name ≠ same file | Unique index on (workspace, sha256) | pytest concurrent dedup; smoke dedup | Verified |
| R16 | Idempotent retry; no duplicate output | Retry only from failed; chunk replace in one commit | pytest retry; smoke 409 on duplicate retry | Verified |
| R17 | Broken file fails without blocking others | Per-job isolation | smoke corrupted PDF failed, others Ready | Verified |
| R18 | Failure stage: extraction vs indexing | `failure_stage` | smoke extraction and indexing failures | Verified |
| R19 | HLD scale assumptions, fairness, cost | `HLD/` | docs | Implemented (design) |
| R20 | Evidence-backed chat; citations; one document or all Ready | Retrieval and chat services | smoke Juniper and Meridian answers with citations | Verified |
| R21 | Buried clause retrieval (not the opening-page lookalike) | Clause chunking and ranking | smoke Cedar page 13, 14 days | Verified |
| R22 | Honest no-answer | Exact not-found response | smoke IBAN | Verified |
| R23 | Conflict / amendment presentation | Deadline answer cites the override and the general rule | smoke Cedar override and notice checks | Verified |
| R24 | Repeat-query cache scoped and invalidated | Revision-keyed cache | pytest cache invalidation; smoke MISS→HIT, new revision MISS | Verified |
| R25 | Two firms, two clients; cross-access denied | Seed script and authorization | smoke | Verified |
| R26 | ≥6 evaluation checks plus a limitation | `evaluation/EVALUATION.md` (15 checks) | evidence JSON | Verified |
| R27 | Public GitHub, live demo, HLD/LLD | Public repo + Render + Neon; HLD/LLD done | https://github.com/AaditGulati/practice-desk · https://practice-desk-eftb.onrender.com | Verified |
| R28 | No credentials or private data in repo | `.gitignore`, `.dockerignore`, secret scan | scans clean | Verified |
