#!/usr/bin/env python3
"""Create an unfamiliar-layout synthetic invoice for evaluation (not a fixture clone)."""

from pathlib import Path

import fitz

OUT = Path(__file__).resolve().parents[1] / "evaluation" / "evidence" / "synthetic_harbor_invoice.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # Distinct layout: left rail vendor strip + right totals (unlike demo grid invoices)
    page.draw_rect(fitz.Rect(40, 40, 180, 800), color=(0.1, 0.2, 0.3), fill=(0.1, 0.2, 0.3))
    page.insert_text((50, 80), "HARBOR QUAY\nSUPPLIES", fontsize=14, color=(1, 1, 1))
    page.insert_text((50, 140), "Vendor\nHarbor Quay Supplies\nGSTIN\n27DEMOHQS001Z5", fontsize=9, color=(1, 1, 1))
    page.insert_text((210, 70), "INVOICE HQ-9088", fontsize=18)
    page.insert_text((210, 100), "Date: 10 Dec 2026   Currency: INR", fontsize=11)
    page.insert_text((210, 130), "Bill to: Practice Desk Evaluation Client", fontsize=11)
    y = 180
    page.insert_text((210, y), "Description                  Qty    Rate      Amount", fontsize=10)
    y += 24
    rows = [
        ("Archive box archival grade", "12", "220.00", "2640.00"),
        ("Lever arch file blue", "40", "95.00", "3800.00"),
        ("Document pouch A4", "100", "18.50", "1850.00"),
    ]
    for desc, qty, rate, amt in rows:
        page.insert_text((210, y), f"{desc:<28} {qty:>4} {rate:>8} {amt:>10}", fontsize=10)
        y += 18
    page.insert_text((210, y + 20), "Subtotal 8290.00", fontsize=11)
    page.insert_text((210, y + 40), "Tax 18% 1492.20", fontsize=11)
    page.insert_text((210, y + 60), "TOTAL DUE 9782.20", fontsize=13)
    doc.save(OUT)
    doc.close()
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
