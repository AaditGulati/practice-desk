# M02 — Document Extraction and OCR

## 1. What was built

A page-aware extraction pipeline for PDF, PNG and JPEG. It produces:

- per-page text and the extraction method used (native, OCR or mixed);
- word boxes;
- pdfplumber tables;
- uncertain-handwriting warnings;
- classified document types;
- invoice fields and line items, each with a source page and bbox;
- GSTIN readings with format normalisation;
- arithmetic reconciliation that flags mismatches and never corrects printed values.

## 2. Why it was required

The brief requires native, scanned and mixed documents; tables with headers, rows and totals; handwriting that is either recognised or flagged; and invoice fields (vendor, number, date, currency, line items, total). Missing values must stay distinct from zero, and mismatches must be reported.

## 3. How it works (simple)

For each page, use the PDF's own text if it has enough; otherwise render the page and OCR it. Keep every word's position. Decide what kind of document it is from its title. If it is an invoice, find labelled header values, parse rows of "description, qty, rate, tax %, amount", read the summary amounts, and check that the numbers add up. Anything uncertain becomes a warning shown in the inspector.

## 4. Technologies used

- PyMuPDF for native text, word boxes and page rendering.
- pdfplumber for tables.
- Tesseract through pytesseract, with orientation detection (OSD) and targeted re-reads.
- Pillow, and `Decimal` for all money.

## 5. Important terminology

- **Layout text:** native words regrouped into visual lines by vertical centre (`native._layout_lines`). It keeps table rows on one line even when the PDF's reading order splits them.
- **Split columns:** OCR emitting all labels and then all amounts (or descriptions, then amounts).
- **Format-normalised GSTIN:** a reading corrected only where the GSTIN layout forces a character class (for example `O`→`0` in a digit slot); flagged "verify".

## 6. Files and modules involved

`backend/app/extraction/`:

- `pipeline.py`: orchestration and persistence.
- `native.py`, `ocr.py`, `tables.py`, `handwriting.py`.
- `invoices.py`: classification, fields, rows and GSTIN logic.
- `reconcile.py`.

API: `backend/app/api/extraction.py`, `backend/app/api/presenters.py`.

## 7. Important functions and classes

- `pipeline.process_document`: clears prior output (which makes retries idempotent), runs `_process_pdf` or `_process_image`, then `parse_invoice_document`, then persists fields, `line_item_N`, warnings and the `reconciliation` field.
- `invoices.classify_document`: checks title keywords on the first line, then the first 8 lines. Types: invoice, credit_note, debit_note, receiving_record, invoice_register, agreement, registration_certificate, notice.
- `invoices.parse_invoice_document(pages, identifier_rereads)`: header fields come from reading-order text first, then layout text. Totals use the last occurrence; tax and charges are summed. Rows go through `_parse_row`, or through `_realign_split_rows` when OCR split the columns.
- `invoices._pair_split_summary`: pairs a block of amount-less summary labels with the next run of bare amounts. Pairing is bottom-aligned and only accepted when the counts agree.
- `invoices.best_gstin(readings)` and `normalize_gstin`: majority vote across independent readings. Layout-constrained substitutions are capped at 3, and the result is reported as `as_read`, `format_normalized` or `unverified`.
- `ocr.reread_labelled_identifiers`: crops each GSTIN line, upscales it and re-OCRs with a character whitelist to get independent readings.
- `reconcile.reconcile_totals` runs four checks: page line items against the page subtotal, line items against the subtotal, subtotal plus tax and charges against the total, and line items against the total (only when there is no subtotal or tax). Status is `ok`, `mismatch`, `partial` (no total found) or `not_checked`.

```python
# backend/app/extraction/reconcile.py — flag, never correct
diff = (computed - expected).copy_abs()
checks.append(ReconciliationCheck(name, computed, expected, diff, diff <= tolerance, page))
```

## 8. Execution flow

Worker claims job, then runs `process_document`:

1. For each page, use native text and blocks if the page has selectable text; otherwise OCR, preceded by orientation correction for images.
2. Run the table pass and the handwriting confidence flags.
3. Collect GSTIN re-reads.
4. Run `parse_invoice_document` over all pages.
5. Run `reconcile_totals` for invoice-like documents.
6. Persist rows.
7. Hand over to the indexer (see M04).

## 9. Relevant algorithms

- **Row regex with arithmetic check.** `qty × rate` must equal the amount within tolerance. If it doesn't, the quantity is dropped as a likely misread, the row is marked `arithmetic_ok=false`, and the printed amount is kept.
- **Bottom-aligned pairing of split summary columns.** It tolerates one heading line above the labels and refuses to pair when the counts differ.
- **GSTIN slot layout** `DDLLLLLDDDDLXZX` with a state-code check. Look-alike substitutions apply only inside the slot class.

## 10. Database interactions

Tables involved: `pages` (text, method, rotation, preview key), `extracted_fields` (value_text, value_numeric, `source_metadata` holding page, bbox, method and readings), `table_extractions`/`table_rows`, `extraction_warnings`. All rows for a document are deleted before re-extraction.

## 11. API interactions

`GET /api/documents/{id}/extraction` returns the inspector payload: fields, line_items, tables, transcription, warnings, reconciliation and document_type. The other routes:

- `/fields`, `/tables`, `/warnings`, `/pages`;
- `/export` (JSON with a `coordinate_system` block);
- `/pages/{n}/preview` (PNG render);
- `/download` (the original file).

## 12. Security considerations

Uploaded content is parsed, never executed or treated as instructions. Failure messages shown to users are stripped of server paths (`workers/processor._user_safe_message`). All routes go through `_load_doc`, which calls `require_client_access`.

## 13. Alternatives considered

- A cloud document-AI service: rejected because of cost, privacy and the API key it requires.
- LLM extraction of fields: not repeatable, and it risks invented values.
- Camelot for tables.

## 14. Why the implemented approach was selected

Deterministic parsing is explainable in the inspector (each value carries its `method` and source line) and testable with synthetic layouts (`tests/test_invoice_layouts.py`). It also cannot invent a total: a missing total stays empty, with a `total_not_found` warning.

## 15. Tests executed and observed results

- `tests/test_invoice_layouts.py` has 10 tests, all passing. They cover multi-page reconciliation, credit-note negatives, split OCR rows, a misread quantity being dropped, a missing total staying empty, non-invoices getting no invoice fields, title-first classification, GSTIN normalisation limits, and split-summary pairing (both positive and negative cases).
- `tests/test_invoices.py` has 3 tests, all passing.
- On the fixtures, the native invoices reconcile exactly (steel, distributor, footwear, text invoice, credit note, synthetic). The scanned invoice is flagged at ₹10 (computed 3,240.00 against 3,250.00 printed). The two-page timber scan is flagged at ₹75: subtotal 232,036.00 plus tax 41,766.48 gives 273,802.48, against 273,877.48 printed. The single timber page images report `partial`, because they show no total.

## 16. Bugs encountered and actual fixes

- Two-column headers merged values ("Northforge Steelworks Document no.: NST-441"). Fixed by `_clean_value`, which cuts at the next `Label:`, and by reading headers from reading-order text first.
- OCR misread GSTINs (`OSDEMOX0205T1ZX`). Fixed with targeted re-reads, voting and layout-constrained normalisation. An unconstrained version once accepted `ZZZZ…` as valid, so substitutions are now capped at 3.
- The timber summary box was OCR'd as labels followed by amounts, so no total was found and the ₹75 discrepancy was missed. Fixed by `_pair_split_summary`; paired values carry a `summary_values_paired_by_position` warning.
- The reconciliation badge said "OK" when only a page subtotal had been checked. It now reports `partial`.
- A corrupted-PDF error exposed the server storage path. Messages are now sanitised.

## 17. Limitations

- CPU Tesseract on handwriting is weak: handwritten notes are flagged, not transcribed reliably.
- Normalised GSTINs still need human verification.
- Unlabelled totals are not inferred.
- Vendor detection on two-column headers can be ambiguous (an `ambiguous_vendor` warning is raised).

## 18. Likely interview questions

**How do you avoid "correcting" a wrong invoice?**
Printed values are stored exactly as read. `reconcile_totals` records computed, printed and difference values, and the UI shows a mismatch badge. Nothing overwrites `total`.

**Why is a misread quantity dropped instead of fixed?**
If `qty × rate ≠ amount`, either value could be wrong. The amount is the auditable figure, so the quantity is set to None and flagged.

**What if OCR splits the summary columns differently on another vendor's invoice?**
Pairing requires a block of at least two labels and a run of bare amounts of equal length (or one fewer, for a heading). Otherwise nothing is paired and the total stays empty with a warning; `test_split_summary_not_paired_when_counts_disagree` covers this.
