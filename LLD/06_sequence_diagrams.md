# Sequence Diagrams

## 1. Upload → searchable (required)

```mermaid
sequenceDiagram
  actor U as User
  participant API as FastAPI
  participant AuthZ as AuthZ
  participant FS as File storage
  participant DB as PostgreSQL
  participant W as Worker
  participant Pipe as Extraction
  participant Idx as Indexer

  U->>API: POST multipart upload
  API->>AuthZ: firm + client membership
  AuthZ-->>API: allow
  API->>API: validate type/size/pages/limits
  API->>API: sha256
  alt duplicate in workspace
    API-->>U: existing document id
  else new
    API->>FS: write original bytes
    API->>DB: insert document Queued + job
    API-->>U: 201 document/job id (before OCR)
    W->>DB: claim job SKIP LOCKED
    W->>Pipe: extract pages/fields/tables
    Pipe->>FS: optional page images
    Pipe->>DB: write extraction rows
    W->>Idx: replace chunks (not visible yet)
    W->>DB: status Ready + bump index_rev (one txn)
    Note over U,Idx: Document now searchable
  end
```

## 2. Evidence-backed question + citation

```mermaid
sequenceDiagram
  actor U as User
  participant API as Chat API
  participant AuthZ as AuthZ
  participant Cache as Evidence cache
  participant FTS as PG FTS
  participant Gen as Answer generator
  participant Cite as Citation API

  U->>API: POST question (client scope)
  API->>AuthZ: authorize
  API->>Cache: lookup key
  alt HIT
    Cache-->>API: ranked evidence
  else MISS
    API->>FTS: search Ready chunks only
    FTS-->>API: ranked hits + context
    API->>Cache: store
  end
  API->>Gen: evidence only
  Gen-->>API: answer + citation ids (validated)
  API-->>U: answer, passages, cache status
  U->>Cite: open citation
  Cite->>AuthZ: re-check
  Cite-->>U: page + bbox/anchor + passage
```

## 3. Failure and retry

```mermaid
sequenceDiagram
  participant W as Worker
  participant DB as PostgreSQL
  actor A as Accountant

  W->>DB: claim job (FOR UPDATE SKIP LOCKED, lease, attempt_count++)
  W->>W: extract raises error
  alt attempts remain
    W->>DB: requeue immediately (status Queued, no backoff)
  else attempt budget exhausted
    W->>DB: status Failed, failure_stage, user-safe error_message
  end
  A->>DB: POST /documents/{id}/retry (authorized)
  alt job is Failed
    DB->>DB: reset attempts, status Queued
  else already queued / processing / ready
    DB-->>A: 409 Conflict
  end
  W->>DB: claim again
  W->>W: extract + index (staged)
  W->>DB: replace chunks, Ready, index_rev++ (one commit)
```
