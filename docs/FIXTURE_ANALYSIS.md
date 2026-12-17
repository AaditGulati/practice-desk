# Fixture Analysis

Source: `UBI_SDE_Dense_Demo_Fixtures` (extracted locally; redistribution permission unclear — keep out of public repo by default).

Values below were established by inspecting the actual files (native text and rendered page images). They must **not** be hardcoded into application extraction rules or answer fallbacks.

## 01 — Juniper Transit

| File | Type | Pages | Notes |
|---|---|---:|---|
| `01_steel_tax_invoice.pdf` | Selectable text | 2 | Supplier **Northforge Steelworks**, GSTIN `05DEMOX0441J1ZX`, doc `NST-441`, total printed `112,406.80` |
| `02_timber_handwritten_scan.pdf` | Scanned (image-only) | 2 | Supplier **Cedarline Timber Company**, GSTIN `05DEMOX0205T1ZX`, doc `CT-205`. Handwritten: “Recheck freight - hold for review”. Intentional reconciliation discrepancy on totals page. |
| `03_safety_footwear_invoice.pdf` | Selectable text | 1 | Supplier **Dockstep Industrial Footwear**, GSTIN `05DEMOX0119D1ZX`, doc `DS-119`. Manufacturer listed as Lockstep Footwear Works (distinct from seller). |

**Expected demo answers (inspection, not app rules):**

- Steel / timber / safety shoes suppliers: Northforge Steelworks; Cedarline Timber Company; Dockstep Industrial Footwear.
- Timber supplier GSTIN: `05DEMOX0205T1ZX`.

## 02 — Meridian Venue Works

| File | Type | Pages | Notes |
|---|---|---:|---|
| `01_steel_distributor_invoice.pdf` | Selectable text | 2 | Seller/distributor **Rivetlane Metals Distribution**, GSTIN `05DEMOX0071R1ZX`, doc `RM-071`. Manufacturer field: **Arcbeam Rolling Works**. |
| `02_credit_note_with_original_reference.pdf` | Selectable text | 1 | Credit note `CN-RM-071` referencing original `RM-071`. |
| `03_manufacturer_registration_scan.pdf` | Scanned | 1 | Registrant **Arcbeam Rolling Works**, GSTIN `05DEMOX0105A1ZX`. Handwritten: “Manufacturer copy - not the seller”. |
| `04_GST_sectionwise_invoice_register.pdf` | Selectable text | 7 | Dense 173-row register with repeated headers, tax lines, credits, amendments. |

**Expected demo answers:**

- Steel supplied by Rivetlane Metals Distribution (bill); manufactured by Arcbeam Rolling Works; manufacturer GSTIN `05DEMOX0105A1ZX` from registration (not the distributor GSTIN).

## 03 — Cedar Fulfilment

| File | Type | Pages | Notes |
|---|---|---:|---|
| `01_cold_chain_service_notice.pdf` | Selectable text | 2 | Incident notice for delayed temperature-controlled shipment `TC-7713`. Explicitly does **not** state a filing/claim deadline; points to the signed agreement. |
| `02_vendor_agreement_24_pages.pdf` | Selectable text | 24 | Section 1: standard-delay remedy within **30 calendar days**. Section 13 (page 13) Schedule C: delayed temperature-controlled shipment remedy within **14 calendar days** (overrides standard). |
| `03_mixed_packet_handwritten_receiving_log.pdf` | Mixed | 2 | Digital cover + handwritten receiving register page. |

**Expected demo answers:**

- Claim deadline for delayed temperature-controlled shipment: **14 calendar days** after scheduled delivery (agreement §13 / Schedule C).
- Service notice does not supply a different deadline; the agreement supplies it.

## 04 — OCR and Recovery

| File | Type | Notes |
|---|---|---|
| `01_text_invoice.pdf` | Selectable text | Clean text invoice for OCR contrast. |
| `03_scanned_invoice.png` | PNG 1080×1400 | Scanned invoice image. |
| `timber_invoice_handwritten_page.png` | PNG 1191×1684 | Same timber page as scan PDF. |
| `timber_invoice_handwritten_rotated.jpg` | JPEG 1684×1191 | Rotated orientation of timber page. |
| `corrupted_invoice_expected_failure.pdf` | Damaged PDF | Must fail processing without blocking other jobs. |

Dedup check: upload identical bytes twice (not alternate format of same visual content).

## Difficult technical risks

1. **Dense 173-row register** — header repetition across pages; must preserve rows/columns.
2. **Handwriting** — legible blue-ink notes on timber and manufacturer registration; ambiguous regions must be flagged, not guessed.
3. **Timber reconciliation discrepancy** — report mismatch; never silently correct printed total.
4. **Long-document retrieval** — find §13 (14 days) rather than §1 (30 days) when asked about temperature-controlled claims.
5. **OCR dependency** — CPU Tesseract; no paid GPU required.
6. **Deployment** — need persistent worker + storage; free-tier often lacks both.
