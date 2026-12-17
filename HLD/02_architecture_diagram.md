# Architecture Diagram

```mermaid
flowchart TB
  subgraph Users
    Owner[Firm owner/admin]
    Acct[Accountant]
    ClientUser[Client user]
  end

  subgraph Browser
    SPA[React SPA]
  end

  subgraph API_Boundary["API boundary (FastAPI)"]
    Auth[Session auth]
    AuthZ[Firm + client authorization]
    UploadAPI[Upload API]
    ExtractAPI[Extraction / export API]
    ChatAPI[Chat / search API]
    CiteAPI[Citation API]
    Metrics[Metrics]
  end

  subgraph Data
    PG[(PostgreSQL\nOLTP + jobs + FTS)]
    FS[(Private file storage)]
    Cache[Retrieval context cache\nfirm/client/index_rev]
  end

  subgraph Workers
    Queue[Job claim SKIP LOCKED]
    Pipe[Extraction pipeline\nnative / table / OCR]
    Indexer[Chunk indexer + revision bump]
  end

  Owner --> SPA
  Acct --> SPA
  ClientUser --> SPA
  SPA --> Auth
  Auth --> AuthZ
  AuthZ --> UploadAPI
  AuthZ --> ExtractAPI
  AuthZ --> ChatAPI
  AuthZ --> CiteAPI
  UploadAPI --> FS
  UploadAPI --> PG
  ExtractAPI --> PG
  ExtractAPI --> FS
  ChatAPI --> PG
  ChatAPI --> Cache
  CiteAPI --> PG
  CiteAPI --> FS
  Queue --> PG
  Queue --> Pipe
  Pipe --> FS
  Pipe --> PG
  Pipe --> Indexer
  Indexer --> PG
```

## Firm and client boundaries

Every document, chunk, chat session, citation, and cache key includes `firm_id` and `client_workspace_id`. Authorization re-checks membership before returning file bytes or citation anchors. Switching clients loads a different chat session namespace; cache keys cannot collide across clients.
