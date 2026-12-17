# Independent Scaling and Fairness

## Scale independently

| Tier | How to scale |
|---|---|
| API | Stateless replicas behind load balancer; sticky sessions optional if session store is DB-backed (it is) |
| OCR workers | Horizontal workers claiming via `SKIP LOCKED`; separate pools for OCR-heavy vs text-only if needed |
| Storage | Object storage (S3-compatible) with firm/workspace prefixes |
| Search | Start with PG FTS; later read replicas or OpenSearch if workspace corpora grow huge |
| Database | Vertical first; connection pooling (PgBouncer); partition large tables by firm_id |
| Inference | Optional external LLM with timeouts; never on critical AuthZ path |

## Fairness / noisy neighbour

- **Per-firm concurrency cap** on processing jobs (prototype: documented; production: enforce in claim SQL).  
- **Global OCR semaphore** per worker process.  
- **Max pages / file size / attempts** hard limits.  
- **Lease timeouts** recover stuck jobs.  
- **API rate limits** per user/firm on upload and chat.  
- **Backpressure**: if oldest queued age > threshold, reject or defer new OCR-heavy uploads with clear error.  

Prototype vs production: demo runs single worker FIFO by `created_at`; production should rotate firms when claiming (`ORDER BY firm_last_scheduled_at NULLS FIRST, created_at`).
