# Production-Scale Design (Conceptual)

> Labels: **Assumption** = planning input; **Estimate** = derived; **Measured** = from prototype when available.

## Assumptions

| Metric | Assumption |
|---|---:|
| Registered accountants | 5,000 |
| Active daily users | 800 |
| Concurrent interactive users (peak) | 120 |
| Average documents uploaded / day | 4,000 |
| Average pages / document | 4 |
| Share requiring OCR | 35% |
| Peak upload rate | 2 docs/sec |
| Average chat queries / day | 12,000 |
| Peak query rate | 8 qps |

## Derived estimates

| Workload | Estimate | Notes |
|---|---|---|
| Pages / day | 16,000 | 4,000 × 4 |
| OCR pages / day | 5,600 | 35% |
| OCR CPU time | ~0.8–2.5 s/page on modern CPU | **Measured band TBD** on fixtures |
| OCR worker-hours / day | ~1.2–4 h equivalent | Bursty; need headroom |
| Peak OCR concurrency target | 8–16 workers | Isolate OCR pool separately from API |
| Queue throughput target | ≥3 docs/sec sustained | Above peak upload |
| File storage growth | ~8–20 GB/month originals | Depends on scans vs text PDFs |
| Extracted/index storage | ~0.3–1× original text volume | Chunks + tsvector |
| DB load | Write-heavy on upload; read-heavy FTS on chat | Partition by firm later if needed |

## Bottlenecks (expected order)

1. OCR CPU  
2. PDF render for large scans  
3. PostgreSQL FTS on very large workspaces without good filters  
4. Cross-zone object storage latency for page previews  

Prototype does **not** provision this capacity; Docker Compose runs 1 API + 1 worker for demo.
