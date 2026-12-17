"""Field-grounded answers: supplier per item, manufacturer GSTIN, clause precedence (synthetic data)."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from sqlalchemy import text

from app.models.document import Document
from app.models.extraction import ExtractedField, Page, SearchableChunk
from app.models.firm import ClientWorkspace, Firm
from app.retrieval import cache as retrieval_cache
from app.retrieval.answer import NOT_FOUND, answer_question
from app.retrieval.indexer import bump_revision


def _workspace(db):
    firm = Firm(id=str(uuid4()), name="S")
    db.add(firm)
    db.flush()
    ws = ClientWorkspace(id=str(uuid4()), firm_id=firm.id, name="W")
    db.add(ws)
    db.flush()
    return firm, ws


def _doc(db, firm, ws, name, pages, fields):
    doc = Document(
        id=str(uuid4()),
        firm_id=firm.id,
        client_workspace_id=ws.id,
        storage_key=f"k/{name}",
        original_filename=name,
        content_type="application/pdf",
        size_bytes=1,
        content_sha256=uuid4().hex + uuid4().hex,
        status="ready",
        page_count=len(pages),
    )
    db.add(doc)
    db.flush()
    for i, body in enumerate(pages, start=1):
        db.add(Page(document_id=doc.id, page_number=i, text_content=body, extraction_method="native"))
        chunk = SearchableChunk(
            document_id=doc.id, client_workspace_id=ws.id, page_number=i, chunk_type="paragraph", content=body
        )
        db.add(chunk)
        db.flush()
        db.execute(
            text("UPDATE searchable_chunks SET search_vector = to_tsvector('english', content) WHERE id = :id"),
            {"id": chunk.id},
        )
    for name_, value, meta in fields:
        db.add(ExtractedField(document_id=doc.id, name=name_, value_text=value, source_metadata={"page": 1, **meta}))
    db.flush()
    return doc


def _ask(db, firm, ws, q):
    retrieval_cache.clear()
    return asyncio.run(answer_question(db, firm_id=firm.id, client_workspace_id=ws.id, question=q))


def test_supplier_per_item_and_supplier_gstin(db):
    firm, ws = _workspace(db)
    _doc(
        db, firm, ws, "paper.pdf",
        ["TAX INVOICE\nSUPPLIER\nLegal name: Alder Paper Mills\nGSTIN: 29ABCDE1234F1Z5\nCopier paper A4\nKraft paper roll"],
        [("document_type", "invoice", {}), ("vendor", "Alder Paper Mills", {}), ("invoice_number", "AP-1", {}),
         ("vendor_gstin", "29ABCDE1234F1Z5", {"method": "as_read", "format_valid": True, "readings": ["29ABCDE1234F1Z5"]})],
    )
    _doc(
        db, firm, ws, "bolts.pdf",
        ["TAX INVOICE\nSUPPLIER\nLegal name: Basalt Hardware\nHex bolts M8\nBolts M10\nManufacturer: Granite Forge"],
        [("document_type", "invoice", {}), ("vendor", "Basalt Hardware", {}), ("invoice_number", "BH-2", {}),
         ("manufacturer", "Granite Forge", {})],
    )
    bump_revision(db, ws.id)
    db.commit()

    res = _ask(db, firm, ws, "Who supplied our paper and bolts? What GSTIN is listed for the paper supplier?")
    assert "Paper: supplied by Alder Paper Mills" in res.answer
    assert "Bolts: supplied by Basalt Hardware" in res.answer
    assert "Granite Forge as manufacturer" in res.answer
    assert "29ABCDE1234F1Z5" in res.answer
    assert res.citations and {c.document_id for c in res.citations} >= set()

    res = _ask(db, firm, ws, "Who is the supplier of bolts?")
    assert res.answer.startswith("Bolts: supplied by Basalt Hardware")
    assert "Alder Paper Mills" not in res.answer


def test_manufacturer_gstin_comes_from_registration_record(db):
    firm, ws = _workspace(db)
    _doc(
        db, firm, ws, "bill.pdf",
        ["TAX INVOICE\nSUPPLIER\nLegal name: Cedar Distributors\nSteel angle 50 mm\nManufacturer: Ember Rolling Works"],
        [("document_type", "invoice", {}), ("vendor", "Cedar Distributors", {}), ("manufacturer", "Ember Rolling Works", {})],
    )
    reg = _doc(
        db, firm, ws, "registration.pdf",
        ["GST Registration Record\nLegal name: Ember Rolling Works\nGSTIN: O7ABCDE1234F1Z5"],
        [("document_type", "registration_certificate", {}), ("legal_name", "Ember Rolling Works", {}),
         ("gstin", "07ABCDE1234F1Z5", {"method": "format_normalized", "normalized": True, "format_valid": True,
                                       "readings": ["O7ABCDE1234F1Z5"]})],
    )
    bump_revision(db, ws.id)
    db.commit()

    res = _ask(db, firm, ws, "Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer?")
    assert "Cedar Distributors" in res.answer
    assert "Ember Rolling Works" in res.answer
    assert "07ABCDE1234F1Z5" in res.answer and "verify" in res.answer
    assert reg.id in {c.document_id for c in res.citations}
    assert len({c.document_id for c in res.citations}) == 2


def test_deadline_prefers_specific_override_and_checks_notice(db):
    firm, ws = _workspace(db)
    _doc(
        db, firm, ws, "agreement.pdf",
        [
            "Services Agreement. Requests must be received within 30 calendar days after delivery.",
            "For a delayed refrigerated shipment, a request must be received within 10 calendar days after "
            "the scheduled delivery date. This specific rule overrides the general deadline in Section 1.",
        ],
        [("document_type", "agreement", {})],
    )
    _doc(
        db, firm, ws, "notice.pdf",
        ["Incident notice. This notice records the delayed refrigerated shipment. It does not state the filing deadline."],
        [("document_type", "notice", {})],
    )
    bump_revision(db, ws.id)
    db.commit()

    res = _ask(db, firm, ws, "What is the deadline for a delayed refrigerated shipment? Does the notice state a different deadline?")
    assert res.answer.startswith("Deadline: 10 calendar days")
    assert "overrides" in res.answer
    assert "30 calendar days" in res.answer
    assert "notice.pdf does not set a different deadline" in res.answer
    assert len(res.citations) >= 2


def test_terms_absent_from_workspace_return_not_found(db):
    firm, ws = _workspace(db)
    _doc(db, firm, ws, "note.pdf", ["Supplier invoice for copier paper."], [("document_type", "invoice", {})])
    bump_revision(db, ws.id)
    db.commit()
    res = _ask(db, firm, ws, "What is the IBAN for this account?")
    assert res.answer == NOT_FOUND
    assert res.citations == []


def test_role_word_alone_does_not_trigger_supplier_answer(db):
    firm, ws = _workspace(db)
    _doc(
        db, firm, ws, "paper.pdf",
        ["TAX INVOICE\nSUPPLIER\nLegal name: Alder Paper Mills\nCopier paper A4"],
        [("document_type", "invoice", {}), ("vendor", "Alder Paper Mills", {}), ("invoice_number", "AP-1", {})],
    )
    bump_revision(db, ws.id)
    db.commit()
    res = _ask(db, firm, ws, "What is the IBAN for the supplier's bank account?")
    assert res.answer == NOT_FOUND


def test_invoice_total_answered_from_fields(db):
    firm, ws = _workspace(db)
    _doc(
        db, firm, ws, "inv.pdf",
        ["TAX INVOICE\nInvoice No: ZX-77\nGrand Total 1,234.50"],
        [("document_type", "invoice", {}), ("invoice_number", "ZX-77", {}),
         ("total", "1,234.50", {"line": "Grand Total 1,234.50"})],
    )
    bump_revision(db, ws.id)
    db.commit()
    res = _ask(db, firm, ws, "What is the total for invoice ZX-77?")
    assert "1,234.50" in res.answer and res.citations
    assert _ask(db, firm, ws, "What is the total for invoice QQ-12?").answer == NOT_FOUND
