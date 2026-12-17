# Limitations

1. **OCR on scans and handwriting.** CPU Tesseract misreads characters (`0`/`O`) and handwriting. GSTINs are normalised only when the read fits the GSTIN layout with at most 3 substitutions. A normalised value is a best reading, not verified, so the UI and answers show the raw reads and say "verify on the cited page". Handwritten figures may be dropped rather than guessed.
2. **Totals are never inferred.** If no labelled total is found, the total stays empty and reconciliation is `partial`. Summary values split from their labels by OCR are paired by position only when label and amount counts line up, and they carry a `summary_values_paired_by_position` warning.
3. **Two-column party blocks.** When supplier and buyer headings share one OCR row, the vendor is taken from the first line under the supplier heading and marked low confidence. With no supplier label at all, a company-suffix line near the top is used, also low confidence, and otherwise the field stays empty.
4. **Lexical retrieval.** PostgreSQL full-text search with boosts; no embeddings. Paraphrased questions with no shared terms can miss and return the not-found answer.
5. **Extractive answers without an LLM key.** Structured answers (supplier, invoice field, deadline) work without a model. Other questions return cited extractive passages rather than prose.
6. **Single worker, FIFO.** Per-firm fair scheduling is designed (HLD) but not implemented. Failed attempts are requeued immediately, without backoff.
7. **Per-process cache.** The answer cache lives in the API process. Revision keys keep it correct, but it isn't shared across replicas (Redis in production).
8. **No automated browser E2E or load tests.**
9. **Docker unverified.** The `Dockerfile` and compose file were reviewed but not built here (Docker is not installed). No public deployment URL exists yet.
