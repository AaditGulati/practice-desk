# Database Design

## ER diagram

```mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ firm_memberships : joins
  users ||--o{ client_memberships : assigned
  firms ||--o{ firm_memberships : has
  firms ||--o{ client_workspaces : owns
  client_workspaces ||--o{ client_memberships : has
  client_workspaces ||--o{ documents : contains
  client_workspaces ||--o{ chat_sessions : has
  client_workspaces ||--|| workspace_index_revisions : tracks
  documents ||--o{ processing_jobs : queued_as
  documents ||--o{ pages : has
  documents ||--o{ extracted_fields : has
  documents ||--o{ extracted_tables : has
  documents ||--o{ extraction_warnings : has
  documents ||--o{ searchable_chunks : indexed_as
  extracted_tables ||--o{ table_rows : contains
  chat_sessions ||--o{ chat_messages : has
  chat_messages ||--o{ citations : cites
```

## Entity purposes

| Table | Purpose |
|---|---|
| users | Account identity; password hash only |
| sessions | Server-side session tokens (hashed) |
| firms | Tenant |
| firm_memberships | User↔firm role (owner/admin/accountant) |
| client_workspaces | Per-client boundary inside a firm |
| client_memberships | Assignment of accountant or client_user |
| documents | Uploaded file metadata + sha256 + status |
| processing_jobs | Persistent queue row with lease |
| pages | Per-page text/OCR transcript |
| extracted_fields | Structured invoice/etc fields + source |
| extracted_tables / table_rows | Dense tables |
| extraction_warnings | Reconciliation / uncertainty flags |
| searchable_chunks | FTS corpus (Ready only published) |
| chat_sessions / chat_messages | Workspace-isolated Q&A |
| citations | Links from answers to chunks/pages |
| workspace_index_revisions | Cache invalidation counter |

## Critical constraints

- `UNIQUE (client_workspace_id, content_sha256)` on documents  
- FKs from documents to firm and client must stay consistent (application checks + FKs)  
- Chunks inserted only when publishing Ready (transactional with status update)  

## Coordinate system

Bounding boxes stored as PDF/image space: origin top-left of the page, units in points (PDF) or pixels (images), fields `x0,y0,x1,y1`. Page numbers are **1-based**. Image documents use page 1.
