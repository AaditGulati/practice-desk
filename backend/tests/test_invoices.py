"""Invoice parsing unit tests — generic patterns, no fixture hardcoding."""

from decimal import Decimal

from app.extraction.invoices import parse_invoice_text
from app.extraction.reconcile import reconcile_totals


def test_parse_generic_invoice_fields():
    text = """
    TAX INVOICE
    Acme Widgets Private Limited
    GSTIN: 22AAAAA0000A1Z5
    Invoice No: INV-1001
    Invoice Date: 12/01/2024
    Currency: INR

    Widget A  2 pcs  100.00  200.00
    Widget B  1 pcs  50.00   50.00

    Grand Total  250.00
    """
    result = parse_invoice_text(text)
    names = {f.name: f for f in result.fields}
    assert names["gstin"].value_text == "22AAAAA0000A1Z5"
    assert names["invoice_number"].value_text == "INV-1001"
    assert names["total"].value_numeric == Decimal("250.00")
    assert names["vendor"].value_text is not None


def test_reconciliation_flags_mismatch_without_correcting():
    from app.extraction.invoices import InvoiceField, LineItem

    items = [
        LineItem(description="A", amount=Decimal("100.00")),
        LineItem(description="B", amount=Decimal("50.00")),
    ]
    fields = [InvoiceField(name="total", value_text="140.00", value_numeric=Decimal("140.00"))]
    recon = reconcile_totals(items, fields)
    assert recon.discrepancy is True
    assert recon.reported_total == Decimal("140.00")
    assert recon.line_sum == Decimal("150.00")
    # Must not mutate reported total
    assert fields[0].value_numeric == Decimal("140.00")


def test_missing_total_is_null_not_zero():
    result = parse_invoice_text("Just a note with no totals.")
    totals = [f for f in result.fields if f.name == "total"]
    assert totals == []
