"""Invoice layout parsing, GSTIN normalization and multi-level reconciliation (synthetic data)."""

from decimal import Decimal

from app.extraction.invoices import (
    best_gstin,
    classify_document,
    normalize_gstin,
    parse_invoice_document,
)
from app.extraction.reconcile import reconcile_totals


def _fields(result):
    return {f.name: f for f in result.fields}


TWO_PAGE_LAYOUT = [
    (
        1,
        """TAX INVOICE
AB-77 | 03 MAR 2027 | INR
SUPPLIER / BILLED FROM
Legal name: Alder Paper Mills Document no.: AB-77
GSTIN: 29ABCDE1234F1Z5
BUYER / BILL TO
Name: Pine Studio Accounts ref: R-1
P-01 Copier paper A4 / lot 1 4802 10 REAM 250.00 12% 2,500.00
P-02 Kraft roll 4804 4 EA 300.00 12% 1,200.00
Page subtotal (excludes tax): INR 3,700.00. Continued.
""",
    ),
    (
        2,
        """SUPPLIER / BILLED FROM
Legal name: Alder Paper Mills
GSTIN: 29ABCDE1234F1Z5
P-03 Envelope pack 4817 5 EA 60.00 12% 300.00
Net taxable value
4,000.00
IGST on taxable rows
480.00
Amount due as printed
4,480.00
""",
    ),
]


def test_multi_page_invoice_fields_rows_and_reconciliation():
    res = parse_invoice_document(TWO_PAGE_LAYOUT)
    f = _fields(res)
    assert res.document_type == "invoice"
    assert f["invoice_number"].value_text == "AB-77"
    assert f["invoice_date"].value_text == "2027-03-03"
    assert f["vendor"].value_text == "Alder Paper Mills"
    assert f["buyer"].value_text == "Pine Studio"
    assert f["vendor_gstin"].value_text == "29ABCDE1234F1Z5"
    assert f["total"].value_numeric == Decimal("4480.00")
    assert f["subtotal"].value_numeric == Decimal("4000.00")
    assert f["tax_total"].value_numeric == Decimal("480.00")
    assert len(res.line_items) == 3
    first = res.line_items[0]
    assert (first.quantity, first.unit_price, first.amount, first.uom) == (
        Decimal("10"),
        Decimal("250.00"),
        Decimal("2500.00"),
        "REAM",
    )
    assert res.page_subtotals == {1: Decimal("3700.00")}
    recon = reconcile_totals(res.line_items, res.fields, page_subtotals=res.page_subtotals)
    assert not recon.discrepancy
    assert {c.name for c in recon.checks} == {
        "page_line_items_vs_page_subtotal",
        "line_items_vs_subtotal",
        "subtotal_plus_tax_and_charges_vs_total",
    }


def test_credit_note_negative_amounts_reconcile():
    pages = [
        (
            1,
            """CREDIT NOTE
Credit note no: CN-9
SUPPLIER
Legal name: Basalt Hardware
R-1 Return: bolts 7318 2 EA -15.00 18% -30.00
Net taxable value -30.00
IGST on taxable rows -5.40
Amount due as printed -35.40
""",
        )
    ]
    res = parse_invoice_document(pages)
    assert res.document_type == "credit_note"
    assert _fields(res)["total"].value_numeric == Decimal("-35.40")
    recon = reconcile_totals(res.line_items, res.fields)
    assert not recon.discrepancy


def test_split_ocr_columns_realign_and_flag_printed_total_mismatch():
    text = """INVOICE QX-5
Date: 01 Feb 2027 | Currency: INR
SUPPLIER BILL TO
Cobalt Prints Pine Studio
Description Qty Unit price
Labels 4 25.00
Ribbons 2 40.00
Amount
100.00
80.00
Printed total: 190.00
"""
    res = parse_invoice_document([(1, text)])
    f = _fields(res)
    assert [li.amount for li in res.line_items] == [Decimal("100.00"), Decimal("80.00")]
    assert all(li.method == "ocr_column_realign" for li in res.line_items)
    assert f["total"].value_numeric == Decimal("190.00")
    assert any(w["code"] == "ambiguous_vendor" for w in res.warnings)
    recon = reconcile_totals(res.line_items, res.fields)
    assert recon.discrepancy
    assert recon.checks[0].difference == Decimal("10.00")
    assert f["total"].value_numeric == Decimal("190.00")  # printed value untouched


def test_split_summary_columns_pair_by_position_and_expose_total_mismatch():
    text = """TAX INVOICE
Invoice No: TS-31
Widget A 2 EA 50.00 18% 100.00
Widget B 1 EA 100.00 18% 100.00
Settlement summary of tax
Net taxable value
GST on taxable rows
Amount due as printed
Notes: deliver to the rear gate.
Amount INR
200.00
36.00
241.00
"""
    res = parse_invoice_document([(1, text)])
    f = _fields(res)
    assert f["subtotal"].value_numeric == Decimal("200.00")
    assert f["tax_total"].value_numeric == Decimal("36.00")
    assert f["total"].value_numeric == Decimal("241.00")
    assert f["total"].source["method"] == "split_column_pairing"
    assert any(w["code"] == "summary_values_paired_by_position" for w in res.warnings)
    recon = reconcile_totals(res.line_items, res.fields)
    mismatch = [c for c in recon.checks if not c.ok]
    assert [c.name for c in mismatch] == ["subtotal_plus_tax_and_charges_vs_total"]
    assert mismatch[0].difference == Decimal("5.00")


def test_split_summary_not_paired_when_counts_disagree():
    text = "INVOICE TS-32\nNet taxable value\nGST on taxable rows\nAmount due\nAmount INR\n200.00\n36.00\n41.00\n99.00\n12.00\n"
    res = parse_invoice_document([(1, text)])
    assert "total" not in _fields(res)


def test_misread_quantity_is_dropped_not_corrected():
    text = "INVOICE ZZ-1\n4421 SEA 198.00 18% 990.00\n"
    res = parse_invoice_document([(1, text)])
    item = res.line_items[0]
    assert item.amount == Decimal("990.00")
    assert item.quantity is None
    assert item.arithmetic_ok is False


def test_missing_total_stays_empty_and_is_reported():
    res = parse_invoice_document([(1, "INVOICE NO-1\nSUPPLIER\nOak Traders\nWidget 1 10.00 10.00\n")])
    assert "total" not in _fields(res)
    assert any(w["code"] == "total_not_found" for w in res.warnings)


def test_non_invoice_documents_get_no_invoice_fields():
    res = parse_invoice_document([(1, "Master Services Agreement\nThe supplier shall deliver within 5 days.")])
    assert res.document_type == "agreement"
    assert [f.name for f in res.fields] == ["document_type"]


def test_classification_uses_title_first():
    assert classify_document([(1, "Incident notice\nRefers to the service agreement")]) == "notice"
    assert classify_document([(1, "Shipment receiving packet\nhandwritten register")]) == "receiving_record"


def test_gstin_normalization_is_layout_constrained():
    # OCR look-alikes in digit slots (O->0) are mapped; length errors are never guessed
    assert normalize_gstin("O7ABCDE1234F1Z5") == "07ABCDE1234F1Z5"
    assert normalize_gstin("O7ABCDE1234F1Z55") is None
    assert normalize_gstin("ZZZZZZZZZZZZZZZ") is None
    value, meta = best_gstin(["O7ABCDE1234F1Z55", "O7ABCDE1234F1Z5", "07ABCDE1234F1Z5"])
    assert value == "07ABCDE1234F1Z5" and meta["method"] == "as_read"
    value, meta = best_gstin(["O7ABCDE1234F1Z5", "O7ABCDE1234F1Z5"])
    assert value == "07ABCDE1234F1Z5" and meta["normalized"] is True
    value, meta = best_gstin(["BAD-ID-123"])
    assert meta["format_valid"] is False
