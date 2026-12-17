# Jobs, Deduplication, Idempotency

## State machine

```
Queued → Processing → Ready
                   → Failed
Failed → Queued (retry if attempt_count < max)
```

Fields: status, stage (`validate|extract|index|publish`), attempt_count, lease_owner, lease_expires_at, last_error, failure_stage (`extraction|indexing`), timestamps.

## Claiming

```sql
UPDATE processing_jobs
SET status='processing', lease_owner=:worker, lease_expires_at=now()+lease,
    started_at=COALESCE(started_at, now()), attempt_count=attempt_count+1
WHERE id = (
  SELECT id FROM processing_jobs
  WHERE status='queued'
     OR (status='processing' AND lease_expires_at < now())
  ORDER BY created_at
  FOR UPDATE SKIP LOCKED
  LIMIT 1
)
RETURNING *;
```

## Deduplication

- SHA-256 of original bytes  
- Scope: `(client_workspace_id, content_sha256)` unique  
- Same bytes → return existing document (and requeue only if Failed)  
- Same filename, different bytes → new document  
- Different workspace → separate document  

## Idempotent retry

Before re-extract/index: delete or upsert pages/fields/tables/chunks for that document_id inside a transaction, then write fresh results, then set Ready + bump index revision.
