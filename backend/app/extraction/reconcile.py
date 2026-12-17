"""Reconcile line amounts vs reported totals — flag discrepancies, never correct."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from app.extraction.invoices import InvoiceField, LineItem


@dataclass
class ReconciliationCheck:
    name: str
    computed: Decimal
    reported: Decimal
    difference: Decimal
    ok: bool
    page: Optional[int] = None

    def as_dict(self) -> dict:
        return {
            "check": self.name,
            "computed": str(self.computed),
            "reported": str(self.reported),
            "difference": str(self.difference),
            "status": "ok" if self.ok else "mismatch",
            "page": self.page,
        }


@dataclass
class ReconciliationResult:
    line_sum: Optional[Decimal]
    reported_total: Optional[Decimal]
    discrepancy: bool
    difference: Optional[Decimal]
    warning_message: Optional[str] = None
    checks: List[ReconciliationCheck] = field(default_factory=list)

    @property
    def mismatches(self) -> List[ReconciliationCheck]:
        return [c for c in self.checks if not c.ok]

    def as_dict(self) -> dict:
        note = "Reported values are never modified; mismatches are flagged for review."
        if not self.checks:
            status = "not_checked"
        elif self.mismatches:
            status = "mismatch"
        elif self.reported_total is None:
            status = "partial"
            note = "No invoice total was found, so only page or subtotal checks ran. " + note
        else:
            status = "ok"
        return {
            "status": status,
            "line_items_sum": str(self.line_sum) if self.line_sum is not None else None,
            "reported_total": str(self.reported_total) if self.reported_total is not None else None,
            "checks": [c.as_dict() for c in self.checks],
            "note": note,
        }


def _field(fields: List[InvoiceField], name: str) -> Optional[Decimal]:
    for f in fields:
        if f.name == name and f.value_numeric is not None:
            return f.value_numeric
    return None


def reconcile_totals(
    line_items: List[LineItem],
    fields: List[InvoiceField],
    tolerance: Decimal = Decimal("0.05"),
    page_subtotals: Optional[Dict[int, Decimal]] = None,
) -> ReconciliationResult:
    amounts = [li.amount for li in line_items if li.amount is not None]
    line_sum = sum(amounts, Decimal("0")) if amounts else None
    reported = _field(fields, "total")
    subtotal = _field(fields, "subtotal")
    tax = _field(fields, "tax_total")
    charges = _field(fields, "other_charges")

    checks: List[ReconciliationCheck] = []

    def check(name: str, computed: Decimal, expected: Decimal, page: Optional[int] = None) -> None:
        diff = (computed - expected).copy_abs()
        checks.append(ReconciliationCheck(name, computed, expected, diff, diff <= tolerance, page))

    for page, page_total in sorted((page_subtotals or {}).items()):
        page_amounts = [li.amount for li in line_items if li.page == page and li.amount is not None]
        if page_amounts and page_total is not None:
            check("page_line_items_vs_page_subtotal", sum(page_amounts, Decimal("0")), page_total, page)

    if line_sum is not None and subtotal is not None:
        check("line_items_vs_subtotal", line_sum, subtotal)
    if reported is not None and subtotal is not None and (tax is not None or charges is not None):
        check(
            "subtotal_plus_tax_and_charges_vs_total",
            subtotal + (tax or Decimal("0")) + (charges or Decimal("0")),
            reported,
        )
    if line_sum is not None and reported is not None and subtotal is None and tax is None:
        check("line_items_vs_total", line_sum + (charges or Decimal("0")), reported)

    mismatches = [c for c in checks if not c.ok]
    msg = None
    if mismatches:
        parts = [
            f"{c.name}{f' (page {c.page})' if c.page else ''}: computed {c.computed} vs printed {c.reported}"
            f" (difference {c.difference})"
            for c in mismatches
        ]
        msg = "Reconciliation mismatch — " + "; ".join(parts) + ". Reported values left unchanged."

    primary = mismatches[0] if mismatches else None
    return ReconciliationResult(
        line_sum=line_sum,
        reported_total=reported,
        discrepancy=bool(mismatches),
        difference=primary.difference if primary else (Decimal("0") if checks else None),
        warning_message=msg,
        checks=checks,
    )
