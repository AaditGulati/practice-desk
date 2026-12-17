"""Answers built from extracted fields (supplier, manufacturer, GSTIN) and clause sentences.

Every rule keys off document roles (supplier block, manufacturer label, registration record),
document types and words taken from the question itself. Nothing here references a specific
fixture; values and citations always come from the workspace's indexed documents.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.extraction import ExtractedField, Page, SearchableChunk
from app.retrieval.search import SearchHit

SUPPLIER_Q_RE = re.compile(
    r"\bwho\s+(?:supplied|sold|provided|delivered)\b|\bwho\s+(?:is|are|was|were)\s+(?:the|our)\s+(?:suppliers?|vendors?|sellers?)\b"
    r"|\bwhich\s+(?:suppliers?|vendors?|sellers?)\b|\blist\s+(?:the\s+|our\s+|all\s+)?(?:suppliers?|vendors?)\b",
    re.I,
)
MANUFACTURER_Q_RE = re.compile(
    r"\bwho\s+(?:manufactured|made|produced)\b|\bwho\s+(?:is|was)\s+the\s+(?:manufacturer|producer)\b", re.I
)
GSTIN_Q_RE = re.compile(r"\bgstin\b|\bgst\s+(?:number|no\.?|registration)\b", re.I)
ROLE_WORD_RE = re.compile(r"\b(?:suppliers?|vendors?|sellers?|manufacturers?)\b", re.I)
INVOICE_FIELD_Q = {
    "total": re.compile(r"\b(?:total|amount\s+due|amount\s+payable|how\s+much)\b", re.I),
    "invoice_date": re.compile(r"\b(?:date|dated|when)\b", re.I),
    "vendor": re.compile(r"\b(?:vendor|supplier|seller|who\s+issued)\b", re.I),
    "currency": re.compile(r"\bcurrency\b", re.I),
}
ITEMS_AFTER_VERB_RE = re.compile(
    r"\b(?:supplied|sold|provided|delivered)\s+(?:us\s+)?(?:with\s+)?(?:our\s+|the\s+)?(.+?)(?:\?|,\s*(?:who|what|which|and\s+who|and\s+what)\b|$)",
    re.I,
)
ITEM_BEFORE_ROLE_RE = re.compile(r"\bfor\s+(?:the|our)\s+([a-z][a-z\s-]{1,40}?)\s+(?:supplier|vendor|seller|manufacturer)\b", re.I)
ITEM_AFTER_ROLE_RE = re.compile(
    r"\b(?:supplier|vendor|seller|manufacturer)s?\s+(?:of|for)\s+(?:the\s+|our\s+)?([a-z][a-z\s,&-]{1,60}?)\s*(?:\?|$|\.)", re.I
)
ITEM_STOP = {"our", "the", "stock", "goods", "items", "item", "material", "materials", "supplies", "products", "it", "us"}
INVOICE_TYPES = ("invoice", "debit_note", "credit_note")

DURATION_RE = re.compile(
    r"\bwithin\s+(\d+)\s+(calendar\s+|business\s+|working\s+)?days?\b|\b(\d+)[- ](calendar|business|working)[- ]days?\b",
    re.I,
)
DEADLINE_Q_RE = re.compile(r"\b(?:deadline|time\s*limit|how\s+long|within\s+how|cut-?off|due\s+by|filing\s+period)\b", re.I)
PRECEDENCE_RE = re.compile(r"\b(?:overrides?|supersed(?:es|ed|e)|takes\s+precedence|prevails?|replaces?)\b", re.I)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")
WORD_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
QUESTION_STOP = {
    "what", "which", "who", "whom", "when", "where", "does", "do", "did", "is", "are", "was", "the", "a", "an",
    "for", "of", "to", "in", "on", "and", "or", "our", "we", "us", "it", "its", "this", "that", "state", "states",
    "different", "supply", "supplies", "agreement", "notice", "document", "documents", "any",
}


@dataclass
class StructuredCitation:
    chunk: SearchableChunk
    quote: str


@dataclass
class StructuredAnswer:
    answer: str
    citations: List[StructuredCitation] = field(default_factory=list)
    kind: str = ""


@dataclass
class DocFacts:
    doc: Document
    fields: Dict[str, ExtractedField]
    text: str


def _stem(word: str) -> str:
    w = word.lower()
    for suffix in ("es", "s"):
        if len(w) > 4 and w.endswith(suffix):
            return w[: -len(suffix)]
    return w


def _words(text: str) -> List[str]:
    return WORD_RE.findall((text or "").lower())


def _load_facts(db: Session, client_workspace_id: str, firm_id: str, document_ids: Optional[Sequence[str]]) -> List[DocFacts]:
    q = select(Document).where(
        Document.client_workspace_id == client_workspace_id,
        Document.firm_id == firm_id,
        Document.status == "ready",
    )
    if document_ids:
        q = q.where(Document.id.in_(list(document_ids)))
    docs = db.scalars(q).all()
    if not docs:
        return []
    ids = [d.id for d in docs]
    fields_by_doc: Dict[str, Dict[str, ExtractedField]] = defaultdict(dict)
    for f in db.scalars(select(ExtractedField).where(ExtractedField.document_id.in_(ids))):
        if not f.name.startswith("line_item_"):
            fields_by_doc[f.document_id].setdefault(f.name, f)
    text_by_doc: Dict[str, List[str]] = defaultdict(list)
    for p in db.scalars(select(Page).where(Page.document_id.in_(ids)).order_by(Page.page_number)):
        text_by_doc[p.document_id].append(p.text_content or "")
    return [DocFacts(d, fields_by_doc.get(d.id, {}), "\n".join(text_by_doc.get(d.id, []))) for d in docs]


def _doc_type(facts: DocFacts) -> str:
    f = facts.fields.get("document_type")
    return (f.value_text if f else None) or "other"


def _value(facts: DocFacts, name: str) -> Optional[str]:
    f = facts.fields.get(name)
    return f.value_text if f and f.value_text else None


def _page(facts: DocFacts, name: str) -> Optional[int]:
    f = facts.fields.get(name)
    return (f.source_metadata or {}).get("page") if f else None


def _cite(db: Session, facts: DocFacts, page: Optional[int], probes: Sequence[Optional[str]]) -> Optional[StructuredCitation]:
    q = select(SearchableChunk).where(SearchableChunk.document_id == facts.doc.id)
    chunks = db.scalars(q.order_by(SearchableChunk.page_number)).all()
    ordered = [c for c in chunks if page is None or c.page_number == page] + [
        c for c in chunks if page is not None and c.page_number != page
    ]
    flat = [(c, " ".join((c.content or "").split())) for c in ordered]
    for probe in probes:
        if not probe:
            continue
        needle = " ".join(probe.split()).lower()
        for c, content in flat:
            idx = content.lower().find(needle)
            if idx >= 0:
                start = max(0, idx - 80)
                return StructuredCitation(c, content[start : idx + len(needle) + 120].strip())
    return None


def _items_from_question(question: str) -> List[str]:
    m = ITEMS_AFTER_VERB_RE.search(question) or ITEM_AFTER_ROLE_RE.search(question)
    if not m:
        return []
    raw = m.group(1)
    parts = re.split(r",|\band\b|&", raw)
    items = []
    for p in parts:
        words = [w for w in _words(p) if w not in ITEM_STOP]
        if words:
            items.append(p.strip(" ?.").removeprefix("our ").strip())
    return items


def _item_score(facts: DocFacts, item: str) -> int:
    text = facts.text.lower()
    score = 0
    for w in _words(item):
        if w in ITEM_STOP or len(w) < 3:
            continue
        score += len(re.findall(rf"\b{re.escape(_stem(w))}", text))
    return score


def _suppliers_for_item(invoices: List[DocFacts], item: str) -> List[DocFacts]:
    scored = [(f, _item_score(f, item)) for f in invoices]
    best = max((s for _, s in scored), default=0)
    if best == 0:
        return []
    chosen = [f for f, s in scored if s >= best * 0.5]
    by_vendor: Dict[str, DocFacts] = {}
    for f in sorted(chosen, key=lambda f: (_doc_type(f) != "invoice", -_item_score(f, item))):
        by_vendor.setdefault(_value(f, "vendor").lower(), f)
    return list(by_vendor.values())


def _gstin_note(field_row: Optional[ExtractedField]) -> str:
    meta = (field_row.source_metadata or {}) if field_row else {}
    if meta.get("normalized"):
        readings = ", ".join(meta.get("readings", [])[:3])
        return f" (OCR read {readings}; normalized to the GSTIN character layout — verify on the cited page)"
    if meta.get("format_valid") is False:
        return " (as read by OCR; it does not pass the GSTIN format check — verify on the cited page)"
    return ""


def _invoice_label(facts: DocFacts) -> str:
    number = _value(facts, "invoice_number")
    kind = "credit note" if _doc_type(facts) == "credit_note" else "invoice"
    return f"{kind} {number}" if number else facts.doc.original_filename


def supplier_answer(db: Session, question: str, all_facts: List[DocFacts]) -> Optional[StructuredAnswer]:
    wants_supplier = bool(SUPPLIER_Q_RE.search(question))
    wants_maker = bool(MANUFACTURER_Q_RE.search(question))
    wants_gstin = bool(GSTIN_Q_RE.search(question)) and bool(ROLE_WORD_RE.search(question))
    if not (wants_supplier or wants_maker or wants_gstin):
        return None
    invoices = [f for f in all_facts if _doc_type(f) in INVOICE_TYPES and _value(f, "vendor")]
    if not invoices:
        return None

    items = _items_from_question(question)
    gstin_item = ITEM_BEFORE_ROLE_RE.search(question)
    gstin_item_name = gstin_item.group(1).strip() if gstin_item else None
    if gstin_item_name and gstin_item_name.lower() not in [i.lower() for i in items]:
        items.append(gstin_item_name)

    asks_maker_gstin = wants_gstin and bool(
        re.search(r"gstin[^?]*manufacturer|manufacturer'?s?\s+gstin", question, re.I)
    )
    show_supplier_line = wants_supplier or not (wants_maker or asks_maker_gstin)

    lines: List[str] = []
    citations: List[StructuredCitation] = []
    cited_ids: set = set()
    matched: Dict[str, List[DocFacts]] = {}

    def add_cite(c: Optional[StructuredCitation]) -> None:
        if c and c.chunk.id not in cited_ids:
            cited_ids.add(c.chunk.id)
            citations.append(c)

    targets = items or [None]
    for item in targets:
        suppliers = _suppliers_for_item(invoices, item) if item else invoices
        if item:
            matched[item.lower()] = suppliers
        if not suppliers:
            if item:
                lines.append(f"{item.capitalize()}: no supplier invoice for this item was found in the indexed documents.")
            continue
        if show_supplier_line:
            parts = []
            for f in suppliers:
                vendor = _value(f, "vendor")
                parts.append(f"{vendor} ({_invoice_label(f)}, {f.doc.original_filename})")
                add_cite(_cite(db, f, _page(f, "vendor"), [vendor, "supplier"]))
            if item:
                lines.append(f"{item.capitalize()}: supplied by {'; '.join(parts)}.")
            else:
                lines.append(f"Suppliers on the indexed invoices: {'; '.join(parts)}.")
        for f in suppliers:
            maker = _value(f, "manufacturer")
            vendor = _value(f, "vendor")
            if maker and maker.lower() != vendor.lower():
                lines.append(
                    f"The {_invoice_label(f)} names {maker} as manufacturer; {vendor} is the billing supplier."
                )
                add_cite(_cite(db, f, _page(f, "manufacturer"), [maker, "Manufacturer"]))
            elif wants_maker and maker:
                lines.append(f"The {_invoice_label(f)} names {maker} as manufacturer.")
                add_cite(_cite(db, f, _page(f, "manufacturer"), [maker, "Manufacturer"]))

    if wants_gstin:
        if asks_maker_gstin or (wants_maker and not gstin_item_name):
            makers = []
            for group in (matched.values() if matched else [invoices]):
                for f in group:
                    m = _value(f, "manufacturer")
                    if m and m not in makers:
                        makers.append(m)
            for maker in makers:
                reg = _registration_for(all_facts, maker)
                if reg:
                    g = reg.fields.get("gstin")
                    lines.append(
                        f"Manufacturer GSTIN for {maker}: {g.value_text}{_gstin_note(g)}, from the GST registration "
                        f"record {reg.doc.original_filename}."
                    )
                    add_cite(_cite(db, reg, _page(reg, "gstin"), [*(g.source_metadata or {}).get("readings", []), "GSTIN"]))
                else:
                    lines.append(
                        f"No GST registration record for {maker} is indexed, so its GSTIN is not available from the documents."
                    )
        else:
            target_groups = (
                [matched.get(gstin_item_name.lower(), [])] if gstin_item_name else list(matched.values()) or [invoices]
            )
            for group in target_groups:
                for f in group:
                    g = f.fields.get("vendor_gstin")
                    vendor = _value(f, "vendor")
                    who = f"the {gstin_item_name} supplier" if gstin_item_name else "the supplier"
                    if g and g.value_text:
                        lines.append(f"GSTIN listed for {who} ({vendor}): {g.value_text}{_gstin_note(g)}.")
                        readings = (g.source_metadata or {}).get("readings", [])
                        add_cite(_cite(db, f, _page(f, "vendor_gstin"), [*readings, "GSTIN"]))
                    else:
                        lines.append(f"No GSTIN for {who} ({vendor}) was found in its invoice.")

    if not lines or not citations:
        return None
    return StructuredAnswer(answer=" ".join(lines), citations=citations, kind="supplier")


def _registration_for(all_facts: List[DocFacts], name: str) -> Optional[DocFacts]:
    target = set(_words(name)) - {"the", "and", "co", "company", "ltd", "limited", "pvt", "private", "works"}
    best, best_overlap = None, 0
    for f in all_facts:
        if _doc_type(f) != "registration_certificate" or "gstin" not in f.fields:
            continue
        names = " ".join(filter(None, [_value(f, "legal_name"), _value(f, "trade_name")]))
        overlap = len(target & set(_words(names)))
        if overlap > best_overlap:
            best, best_overlap = f, overlap
    return best


def _sentences(text: str) -> List[str]:
    flat = " ".join((text or "").split())
    return [s.strip() for s in SENTENCE_SPLIT_RE.split(flat) if s.strip()]


def _duration_text(sentence: str) -> Optional[str]:
    m = DURATION_RE.search(sentence)
    if not m:
        return None
    if m.group(1):
        return f"{m.group(1)} {(m.group(2) or '').strip()} days".replace("  ", " ")
    return f"{m.group(3)} {m.group(4).lower()} days"


def deadline_answer(
    db: Session, question: str, hits: List[SearchHit], all_facts: List[DocFacts]
) -> Optional[StructuredAnswer]:
    if not DEADLINE_Q_RE.search(question):
        return None
    q_terms = {_stem(w) for w in _words(question) if w not in QUESTION_STOP and len(w) > 2}
    candidates = []
    for rank, h in enumerate(hits):
        for s in _sentences(h.content):
            if not _duration_text(s):
                continue
            s_terms = {_stem(w) for w in _words(s)}
            overlap = len(q_terms & s_terms)
            candidates.append((overlap, -rank, s, h))
    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    overlap, _, best_sentence, best_hit = candidates[0]
    if overlap == 0:
        return None
    chunks = {c.id: c for c in db.scalars(select(SearchableChunk).where(SearchableChunk.id.in_([h.chunk_id for h in hits])))}
    citations: List[StructuredCitation] = []
    best_chunk = chunks.get(best_hit.chunk_id)
    if best_chunk:
        citations.append(StructuredCitation(best_chunk, best_sentence))

    duration = _duration_text(best_sentence)
    source_name = best_hit.original_filename or "the agreement"
    lines = [f"Deadline: {duration}. \u201c{best_sentence}\u201d ({source_name}, page {best_hit.page_number})."]

    precedence = [s for s in _sentences(best_hit.content) if PRECEDENCE_RE.search(s) and s != best_sentence]
    if precedence:
        lines.append(f"\u201c{precedence[0]}\u201d")
    others = []
    for ov, _, s, h in candidates[1:]:
        d = _duration_text(s)
        if d and d != duration and h.document_id == best_hit.document_id and (d, h.page_number) not in [(o[0], o[2].page_number) for o in others]:
            others.append((d, s, h))
    if others:
        d, s, h = others[0]
        qualifier = "which the cited clause overrides" if precedence else "review which rule applies"
        lines.append(f"The same document also states {d} on page {h.page_number} (\u201c{s}\u201d), {qualifier}.")
        if chunks.get(h.chunk_id):
            citations.append(StructuredCitation(chunks[h.chunk_id], s))

    # Other document types named in the question (e.g. "does the notice state ...")
    asked_types = {t for t in ("notice", "invoice", "agreement", "schedule", "contract") if re.search(rf"\b{t}\b", question, re.I)}
    for f in all_facts:
        dtype = _doc_type(f)
        if f.doc.id == best_hit.document_id or dtype not in asked_types:
            continue
        own = [s for s in _sentences(f.text) if _duration_text(s)]
        if own:
            lines.append(f"The {dtype} {f.doc.original_filename} states its own period: \u201c{own[0]}\u201d.")
            c = _cite(db, f, None, [own[0][:60]])
        else:
            referral = next(
                (s for s in _sentences(f.text) if re.search(r"\b(deadline|interval|period|time\s+limit)\b", s, re.I)),
                None,
            )
            if referral:
                lines.append(f"The {dtype} {f.doc.original_filename} does not set a different deadline: \u201c{referral}\u201d")
                c = _cite(db, f, None, [referral[:60]])
            else:
                lines.append(f"The {dtype} {f.doc.original_filename} does not mention a deadline.")
                c = None
        if c and c.chunk.id not in {x.chunk.id for x in citations}:
            citations.append(c)
    return StructuredAnswer(answer=" ".join(lines), citations=citations, kind="deadline")


def structured_answer(
    db: Session,
    *,
    firm_id: str,
    client_workspace_id: str,
    question: str,
    hits: List[SearchHit],
    document_ids: Optional[Sequence[str]] = None,
) -> Optional[StructuredAnswer]:
    facts = _load_facts(db, client_workspace_id, firm_id, document_ids)
    if not facts:
        return None
    return (
        invoice_field_answer(db, question, facts)
        or supplier_answer(db, question, facts)
        or deadline_answer(db, question, hits, facts)
    )


def invoice_field_answer(db: Session, question: str, all_facts: List[DocFacts]) -> Optional[StructuredAnswer]:
    """'What is the total of invoice AB-12?' — answered from that invoice's extracted fields."""
    tokens = {t.upper() for t in re.findall(r"\b[A-Za-z]{1,6}[-/]?\d[\w\-/]*\b", question)}
    if not tokens:
        return None
    wanted = [name for name, pattern in INVOICE_FIELD_Q.items() if pattern.search(question)]
    if not wanted:
        return None
    for f in all_facts:
        number = (_value(f, "invoice_number") or "").upper()
        if not number or number not in tokens:
            continue
        lines, citations = [], []
        for name in wanted:
            value = _value(f, name)
            label = name.replace("_", " ")
            if value is None:
                lines.append(f"The {label} of {_invoice_label(f)} was not found in the document.")
                continue
            lines.append(f"The {label} of {_invoice_label(f)} ({f.doc.original_filename}) is {value}.")
            meta = f.fields[name].source_metadata or {}
            c = _cite(db, f, meta.get("page"), [meta.get("line"), value])
            if c and c.chunk.id not in {x.chunk.id for x in citations}:
                citations.append(c)
        if "total" in wanted and "reconciliation" in f.fields:
            recon = f.fields["reconciliation"].source_metadata or {}
            if recon.get("status") == "mismatch":
                lines.append("Note: the printed total does not reconcile with the extracted rows; see the inspector.")
        if citations:
            return StructuredAnswer(answer=" ".join(lines), citations=citations, kind="invoice_field")
    return None
