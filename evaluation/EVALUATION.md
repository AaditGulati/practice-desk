# Evaluation — Practice Desk

Repeatable checks with results observed on 2026-12-17 (smoke run `2026-12-17T17:20:14Z`, 53/53 passed). The machine-written record is `evaluation/evidence/smoke_results.json`. To reproduce: seed and import fixtures (README), start the API and worker, then run `python scripts/smoke_test.py`.

Expected values below come from the brief and fixtures. They appear only in this evaluation material and `scripts/smoke_test.py`, never in application code.

| ID | Input | Expected | Observed | Status |
|---|---|---|---|---|
| E01 | Juniper `01_steel_tax_invoice.pdf` (2-page native PDF) | Vendor, invoice number, 30 line items, totals reconcile | Vendor Northforge Steelworks, NST-441, 30 rows; page subtotal 55,613.00, subtotal 95,260.00, total 112,406.80; all three checks `ok` | Pass |
| E02 | Juniper `02_timber_handwritten_scan.pdf` (scan with handwriting) | OCR text, GSTIN, uncertain regions flagged, totals checked without correction | `uncertain_ocr` warnings present. GSTIN reported as `05DEMOX0205T1ZX` together with the raw OCR reads (`OS5DEMOX0205T1ZXX`, `OSDEMOX0205T1ZX`, `O5DEMOX0205T1ZX`) and a "verify on the cited page" caveat. Printed amount due 273,877.48 vs subtotal plus tax 273,802.48: **mismatch ₹75.00 flagged**, printed value kept | Pass (with OCR caveat) |
| E03 | OCR lab `03_scanned_invoice.png` | Arithmetic discrepancy surfaced, not silently fixed | `line_items_vs_total`: computed 3,240.00, reported 3,250.00, **mismatch ₹10.00** | Pass |
| E04 | OCR lab `timber_invoice_handwritten_page.png` (single page, no total line) | Total left empty, no guess | Total empty; reconciliation `partial` (only page/subtotal checks possible) | Pass |
| E05 | Juniper: "Who supplied steel, timber and safety shoes, and what GSTIN is listed for the timber supplier?" | Three suppliers mapped to items; manufacturer not reported as supplier; timber GSTIN | Northforge (steel, NST-441), Cedarline (timber, CT-205), Dockstep (shoes, DS-119); Lockstep named only as manufacturer; GSTIN as in E02; 4 citations | Pass |
| E06 | Meridian: seller vs manufacturer of steel and manufacturer GSTIN | Distributor is the supplier; manufacturer GSTIN from the registration record | Rivetlane Metals Distribution (RM-071) as supplier; Arcbeam Rolling Works as manufacturer; GSTIN `05DEMOX0105A1ZX` from `03_manufacturer_registration_scan.pdf` (OCR reads shown, verify caveat); bill and registration cited separately | Pass (with OCR caveat) |
| E07 | Cedar: claim deadline for a delayed temperature-controlled shipment | 14 calendar days from the specific clause; general 30-day rule not used | "14 calendar days", quoting the clause on page 13 of `02_vendor_agreement_24_pages.pdf`; notes the 30-day rule on page 11 is overridden and the notice does not change it | Pass |
| E08 | Unsupported question (bank IBAN) | Exactly `Not found in the indexed documents.` | Exact string | Pass |
| E09 | Same question twice | Second answer served from cache | MISS then HIT; a newly Ready document bumps the index revision and the next ask is a MISS | Pass |
| E10 | Same file uploaded again; two identical uploads at once | One searchable record | Existing document returned with `deduplicated: true`; the concurrent race test creates one row (pytest) | Pass |
| E11 | `corrupted_invoice_expected_failure.pdf` | Fails clearly; other documents continue | `failed / extraction / Failed to open PDF: the file is corrupted or not a readable PDF`; all other fixtures Ready | Pass |
| E12 | Injected indexing failure, then retry | Failure visible; retry works once; duplicate retry refused | `failed / indexing`; retry 200; second retry 409; document back to Ready | Pass |
| E13 | Question about a document that is still processing | Answer only from Ready documents | `Not found in the indexed documents.` while processing; after Ready, "The total of invoice HQ-9088 (synthetic_harbor_invoice.pdf) is 9782.20." | Pass |
| E14 | Unfamiliar synthetic invoice (`scripts/make_synthetic_invoice.py`) | Extracted without fixture-specific rules | Fields and total extracted; answered from fields | Pass |
| E15 | Cross-tenant access (9 routes), unassigned accountant, client user | 403 everywhere | 403 on every probe; client user sees only their own client | Pass |

## Limitation to address next

CPU Tesseract misreads GSTIN characters on scans (`0`↔`O`, extra characters). The app normalises a read only when it fits the GSTIN character layout with at most 3 substitutions, always shows the raw reads, and asks the user to verify. The next step is a selective vision-model pass on low-confidence crops only, with redaction, timeouts and per-firm opt-in.
