# API Contracts

Base URL: `/api`. Authentication: HttpOnly cookie `pd_session` (credentials included). Unauthorized → `401`. Forbidden → `403`.

Aligned with the React client in `frontend/src/lib/api.ts`.

## Auth

### POST `/api/auth/register`

Body: `{ "email", "password", "full_name" }`  
Response `201`: user object. Does **not** join any existing firm.

### POST `/api/auth/login`

Body: `{ "email", "password" }` → sets session cookie; returns user.

### POST `/api/auth/logout`

Clears session. `204`.

### GET `/api/auth/me`

Current user or `401`.

## Firms & clients

### POST `/api/firms` — `{ "name" }` → firm (caller becomes owner)

### GET `/api/firms` — firms for current user

### GET `/api/firms/{firm_id}`

### GET `/api/firms/{firm_id}/members` — firm staff (firm members only; client users get `403`)

### POST `/api/firms/{firm_id}/members` — `{ "email", "role": "owner"|"admin"|"accountant" }` (owner/admin); the user must already be registered

### POST `/api/firms/{firm_id}/clients` — `{ "name" }` (owner/admin)

### GET `/api/firms/{firm_id}/clients` — filtered to assigned clients for accountants and client users

### GET `/api/firms/{firm_id}/clients/{client_id}`

### POST `/api/firms/{firm_id}/clients/{client_id}/members`

Body: `{ "email", "role": "accountant"|"client_user" }`

### GET `/api/firms/{firm_id}/clients/{client_id}/members`

## Documents

### POST `/api/firms/{firm_id}/clients/{client_id}/documents`

`multipart/form-data` field `files` (one or more).  
Validates type/size/limits; SHA-256 dedup; enqueues job; returns **before** OCR.

Response example:

```json
{
  "documents": [
    {
      "id": "...",
      "original_filename": "invoice.pdf",
      "status": "queued",
      "deduplicated": false,
      "job_id": "..."
    }
  ],
  "errors": [{ "filename": "notes.txt", "detail": "Unsupported file type ..." }]
}
```

Rejected files are listed under `errors` without failing the rest of the batch. An identical file already in the workspace returns the existing document with `deduplicated: true` (also under concurrent uploads, enforced by `uq_doc_workspace_sha256`).

### GET `/api/firms/{firm_id}/clients/{client_id}/documents` → `{ items: DocumentOut[], total }`

`DocumentOut`: `id, firm_id, client_workspace_id, original_filename, content_type, size_bytes, content_sha256, status, page_count, created_at, updated_at, job_id, deduplicated`, plus latest-job state `stage, failure_stage, error_message, attempts`. `error_message` is user-safe (no server paths).

### GET `/api/documents/{id}` · GET `/api/documents/{id}/job`

### GET `/api/documents/{id}/download` — authorized original download

### GET `/api/documents/{id}/pages` · `/fields` · `/tables` · `/warnings`

### GET `/api/documents/{id}/pages/{n}/preview` — rendered page PNG

### GET `/api/documents/{id}/extraction` — fields, tables, warnings, reconciliation, transcription

### GET `/api/documents/{id}/export` — structured JSON export with source metadata

### POST `/api/documents/{id}/retry` — requeue a failed job; `409` if the document is not in `failed` state (for example already queued)

### DELETE `/api/documents/{id}` — firm staff only (`403` for client users); removes stored files and bumps the workspace index revision so cached answers are invalidated

## Chat & citations

### GET `/api/firms/{firm_id}/clients/{client_id}/chat/sessions`

### POST `/api/firms/{firm_id}/clients/{client_id}/chat/sessions` — optional `{ "title" }`

### GET `/api/firms/{firm_id}/clients/{client_id}/chat/sessions/{sid}/messages`

### POST `/api/firms/{firm_id}/clients/{client_id}/chat/sessions/{sid}/messages`

Body:

```json
{
  "question": "What GSTIN is listed for the timber supplier?",
  "document_id": null
}
```

`document_id` null = all Ready docs in workspace.

Response (`ChatMessageOut`): `id, session_id, role, content, meta { used_llm, evidence_ids, cache_status }, created_at, citations[]`, plus top-level `cache_status`: `HIT`|`MISS` and boolean `cache_hit`.

`CitationOut`: `id, chunk_id, document_id, page_number, quote, content, original_filename`, viewer aliases `page, passage, document_filename, page_image_url`, and `bbox` normalised to 0–1 page fractions `{x, y, width, height, normalized: true, source: {x0, y0, x1, y1}}`.

### POST `/api/firms/{firm_id}/clients/{client_id}/chat`

One-shot ask. Body `{ "question", "document_id"?, "scope"?, "session_id"? }`; creates or reuses a session; same response as above.

### POST `/api/chat/sessions` — flat alternative: `{ "firm_id", "client_workspace_id", "title"?, "document_filter"? }`

Sessions are private to the user who created them.

### GET `/api/citations/{citation_id}`

Re-checks AuthZ; returns document/page/bbox/passage for viewer.

## Ops

### GET `/api/health` — public liveness

### GET `/api/metrics` — uptime, counters, queue depth, oldest queued age. Requires login; outside development also requires header `X-Metrics-Token` equal to `METRICS_TOKEN` (otherwise `403`).

### POST `/api/admin/test/fail-inject`

Body `{ "document_id", "failure_stage": "extraction"|"indexing", "message"? }`. Requires login and access to the document's workspace, and either a development `ENV` (`development`, `dev`, `test`, `local`) or header `X-Fail-Inject-Token` equal to `FAIL_INJECT_TOKEN`. Disabled (`403`) in production when no token is configured.
