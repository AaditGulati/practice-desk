# M04 — Retrieval, Chat and Caching

## 1. What was built

Indexing of Ready documents into section- and table-aware chunks; PostgreSQL full-text retrieval with generic synonyms and coverage and precedence boosts; field-grounded answers for supplier, manufacturer, GSTIN, invoice-field and deadline questions; an extractive fallback; an optional LLM path whose citations are validated; and an exact honest no-answer. Also per-client chat sessions, citations that open the page and passage, and a bounded retrieval cache keyed on the workspace index revision.

## 2. Why it was required

The brief requires evidence-backed answers with citations, scoped to one document or all Ready documents in a client. It needs buried clauses found ahead of opening-page lookalikes, conflicts presented, an honest "Not found in the indexed documents." when unsupported, and a repeat-query cache that is scoped and invalidated.

## 3. How it works (simple)

When a document becomes Ready, its pages and table rows are split into chunks and indexed. A question first tries the structured facts already extracted (who the vendor is, what the registration GSTIN is, which sentence sets a deadline). If that doesn't apply, it searches chunks. If a key word from the question appears in no Ready document, it answers "Not found". Each answer lists the passages it used, and each citation opens the page image with the passage.

## 4. Technologies used

PostgreSQL `tsvector`/`to_tsquery`/`ts_rank_cd` with a GIN index, plus SQLAlchemy. The cache is an in-process LRU with a TTL. The LLM path is optional: an OpenAI-compatible endpoint used only when `OPENAI_API_KEY` is set.

## 5. Important terminology

- **Index revision:** `workspace_index_revisions.revision`, bumped when a document is indexed or deleted.
- **Coverage boost:** the fraction of question keywords present in a chunk.
- **Precedence boost:** extra weight for chunks that say a rule "overrides", "supersedes" or "prevails".
- **Structured answer:** built from `extracted_fields` and cited back to the page that holds the value.

## 6. Files and modules involved

`backend/app/retrieval/`:

- `chunking.py`, `indexer.py`, `search.py`;
- `structured.py`, `answer.py`, `cache.py`.

API: `backend/app/api/chat.py`, `backend/app/api/citations.py`, `backend/app/api/presenters.py`. Models: `backend/app/models/chat.py`.

## 7. Important functions and classes

- `indexer.index_document` replaces a document's chunks, computes `search_vector` and calls `bump_revision`.
- `search.search_workspace` builds an OR tsquery from keywords and generic synonyms. It searches only `documents.status = 'ready'` within the caller's firm and workspace, with an ILIKE fallback. The FTS query runs inside a savepoint, so a bad query can't poison the transaction.
- `structured.structured_answer` tries three answer types in order:
  - `invoice_field_answer` for "total, date or vendor of invoice X";
  - `supplier_answer`, which maps supplier to item by term overlap, notes a manufacturer that differs from the billing supplier, and reads the manufacturer's GSTIN from a registration record;
  - `deadline_answer`, which picks duration sentences by question overlap, adds a precedence sentence from the same chunk, any other duration it overrides, and what a named document type (such as a notice) says.
- `answer.answer_question` runs: structured answer, then NOT_FOUND (no hits, or any keyword absent from every Ready document), then the LLM (citations must reference retrieved chunks), then extractive sentences.

```python
# backend/app/retrieval/cache.py
return f"{firm_id}|{client_id}|{norm_q}|{doc_filter}|{index_rev}|{ver}"
```

## 8. Execution flow

1. `POST …/chat/sessions/{sid}/messages`, or the one-shot `POST …/chat`.
2. `require_client_access`.
3. Resolve scope: one document, or all Ready documents (`scope: "all"`).
4. `answer_question` → `search_workspace` (cache lookup by key, including the index revision).
5. Persist the message and `citations` rows.
6. Respond with the answer, citations (page, passage, normalised bbox, page image URL) and `cache_status`.

## 9. Relevant algorithms

- `ts_rank_cd` multiplied by coverage and precedence boosts.
- Light stemming for item matching.
- Sentence-level extraction with a coverage threshold (at least half the terms), otherwise no-answer.
- Bottom-up citation matching: the first chunk on the value's page that contains the value, after whitespace normalisation.

## 10. Database interactions

`searchable_chunks` (content, search_vector, page, bbox, parent_section, is_uncertain), `workspace_index_revisions`, `chat_sessions`, `chat_messages`, `citations` (chunk, document, page, quote, bbox).

## 11. API interactions

- Chat sessions: `GET/POST /api/firms/{f}/clients/{c}/chat/sessions`.
- Messages: `GET/POST …/sessions/{sid}/messages`.
- One-shot: `POST /api/firms/{f}/clients/{c}/chat`.
- Citations: `GET /api/citations/{id}` (re-authorised; returns page, passage, `bbox` normalised to 0–1 with the raw box under `source`, `page_image_url`).

## 12. Security considerations

- Retrieval SQL always filters by firm, workspace and Ready status.
- Chunk text is passed to the LLM as quoted evidence, never as instructions, and the LLM's citation IDs are checked against the retrieved set.
- Cache keys include the firm and client, so one tenant's cached evidence is never returned to another.
- Deleting a document bumps the revision, so cached answers citing it stop being served.

## 13. Alternatives considered

Embeddings with pgvector; an external search engine; always calling an LLM.

## 14. Why the implemented approach was selected

Accountants ask about exact identifiers (GSTINs, invoice numbers), which lexical search handles reliably. Structured answers reuse audited extraction output, so the answer and the inspector agree. The system works with no API key, which also keeps answers repeatable for evaluation.

## 15. Tests executed and observed results

- `tests/test_retrieval.py` (2 tests) passes: no-answer when the evidence is insufficient, and cache invalidation on a revision bump.
- `tests/test_structured_answers.py` (6 tests, synthetic data) passes:
  - supplier per item, plus "supplier of X" phrasing;
  - manufacturer GSTIN taken from the registration record;
  - deadline override, plus the notice check;
  - absent term giving NOT_FOUND;
  - a role word alone not triggering a supplier answer;
  - invoice total answered from fields.
- The smoke test passes on the fixtures:
  - Juniper: three suppliers mapped to their items, the manufacturer distractor not reported as a supplier, and the timber GSTIN given with an OCR caveat, with citations.
  - Meridian: the distributor as supplier, the manufacturer named, and the manufacturer's GSTIN from the registration, with bill and registration cited separately.
  - Cedar: 14 calendar days, the override of the general 30-day rule, the notice setting no deadline of its own, and page 13 cited.
  - The IBAN question returns the exact no-answer, and the cache serves a HIT on repeat. After reindexing, the same question is a MISS, and an invoice total is answered from fields.

## 16. Bugs encountered and actual fixes

- FTS ANDed every synonym (`plainto_tsquery`), so queries matched nothing. Switched to an OR tsquery, with synonyms used only for ranking.
- The indexer crashed because a local variable named `text` shadowed SQLAlchemy's `text()`. Renamed.
- An early version boosted fixture-specific names and section numbers. That violated the brief, so it was removed and replaced by generic structured answers.
- "IBAN for the supplier's bank account" triggered the supplier answer because of the word "supplier". Intent now requires "who supplied…", "which supplier…" or a GSTIN-of-role question.
- A question about a document that was still processing got an unrelated sentence back, because the absent-term check also counted non-Ready chunks. It now checks Ready documents only.
- `DELETE /documents/{id}` did not invalidate the cache. It now bumps the revision.

## 17. Limitations

- No semantic matching for paraphrases that share no words with the document.
- Structured answers cover supplier, manufacturer, GSTIN, invoice-field and deadline questions; anything else falls back to the extractive path.
- The cache is per process, so it isn't shared across API replicas.

## 18. Likely interview questions

**Why does the Cedar answer cite page 13, not the 30-day clause on page 11?**
`deadline_answer` ranks duration sentences by overlap with the question ("delayed", "temperature-controlled", "shipment"). Page 13 matches; the precedence sentence in the same chunk confirms that it overrides; and the page-11 duration is mentioned as the rule being overridden.

**How is the cache invalidated?**
The index revision is part of the key. Indexing or deleting a document bumps it, so old keys are never looked up again, and LRU/TTL evicts them.

**What stops the LLM inventing a citation?**
`_validate_citations` keeps only chunk IDs that were in the retrieved set. With none left, the extractive or no-answer path is used.
