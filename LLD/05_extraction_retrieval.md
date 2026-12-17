# Extraction and Retrieval

## Extraction routing (per page)

1. Measure native text density via PyMuPDF.  
2. If dense enough → native blocks + pdfplumber tables.  
3. Else → render @ OCR_DPI, orientation fix, Tesseract `image_to_data`.  
4. Mixed pages: prefer native; OCR only image regions when detectable; avoid duplicating overlapping text.  
5. Invoice heuristic parse → fields + line items (Decimal; missing → null).  
6. Reconcile line sums vs reported total → warning if mismatch.  
7. Low OCR confidence → `extraction_warnings` with source crop/bbox.

## Chunking

- Paragraph / clause blocks for agreements  
- Table rows as individual chunks with header context  
- Structured fields as entity chunks (vendor, GSTIN, invoice no.)  

## Ranking

`score = ts_rank + exact_gstin_boost + invoice_id_boost + phrase_boost`  
Return top-k with parent section expansion.

## No-answer

If top evidence score below threshold or none answer the question →  
`Not found in the indexed documents.`

## Cache

Key: `firm|client|norm_q|doc_filter|index_rev|retriever_ver`  
Capacity 256; TTL 1h; invalidate when index revision increments.  
Authorize before read; revalidate chunk IDs on HIT.
