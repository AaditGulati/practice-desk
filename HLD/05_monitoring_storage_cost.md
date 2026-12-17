# Monitoring, Storage, and Cost

## Prototype signals (`/api/metrics`)

- Queue depth (Queued)  
- Oldest queued job age  
- Jobs completed / failed counters  
- Extraction vs indexing failure counts  
- Retry counts  
- Query latency samples  
- Cache HIT/MISS  

## Failure handling

| Dependency | Behaviour |
|---|---|
| OCR (Tesseract) missing | Job fails at extraction with clear error; other jobs continue |
| LLM unavailable | Evidence fallback answers; no fabrication |
| Worker crash | Lease expires; another worker reclaims |
| DB outage | API unhealthy; no silent data loss of acknowledged uploads if FS write succeeded before commit — use transactional ordering: FS then DB job row |

## Storage layout

```
storage/{firm_id}/{client_id}/{document_uuid}/original
storage/{firm_id}/{client_id}/{document_uuid}/pages/{n}.png
```

Served only through authorized endpoints.

## Cost trade-offs

- Prefer native text over OCR when selectable text exists.  
- Invoke expensive handwriting/vision only on low-confidence regions (prototype: Tesseract conf flags).  
- Cache ranked evidence to cut repeat FTS cost.  
- Prototype infra ≈ single small VM + managed Postgres; production OCR dominates CPU cost.
