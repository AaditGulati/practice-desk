"""Generic invoice field parsing from extracted text — no fixture hardcoding.

All rules key off generic accounting labels (supplier, bill to, amount due, subtotal, GST,
quantity x rate = amount). Values always come from document text; anything not found stays
None (never 0), and arithmetic checks only flag, never correct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Sequence, Tuple

AMOUNT_PAT = r"-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}"
AMOUNT_RE = re.compile(rf"(?<![\w.,])({AMOUNT_PAT})(?![\d,])")
AMOUNT_ONLY_RE = re.compile(rf"^\s*(?:INR|USD|EUR|GBP|Rs\.?|₹)?\s*({AMOUNT_PAT})\s*$", re.I)

# Standard GSTIN layout: 2-digit state, 10-char PAN, entity code, 'Z', checksum
GSTIN_STRICT_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9])\b")
GSTIN_LABEL_RE = re.compile(r"GSTIN[^:\n]{0,20}:\s*([A-Za-z0-9\-]{6,20})", re.I)
# Legacy loose pattern kept for generic text (e.g. "GSTIN: 22AAAAA0000A1Z5")
GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z0-9]{10}[A-Z0-9]{3})\b", re.I)

MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
DATE_PAT = rf"\d{{1,2}}[\/\-.]\d{{1,2}}[\/\-.]\d{{2,4}}|\d{{1,2}}\s+(?:{MONTHS})[a-z]*\.?,?\s+\d{{4}}"
DATE_TOKEN_RE = re.compile(rf"\b({DATE_PAT})\b", re.I)
DATE_LABEL_RE = re.compile(
    rf"(?:invoice\s+date|date\s+of\s+issue|issue\s+date|dated|date)\s*[:.\-]?\s*({DATE_PAT})", re.I
)

ID_PAT = r"[A-Z0-9][A-Z0-9\-/]*\d[A-Z0-9\-/]*"
INVOICE_NO_LABEL_RE = re.compile(
    rf"(?:invoice|bill|credit\s*note|debit\s*note|document|doc)\s*(?:no\.?|number|#)\s*[:.\-]?\s*({ID_PAT})",
    re.I,
)
TITLE_ID_RE = re.compile(
    rf"^(?:tax\s+)?(?:invoice|credit\s+note|debit\s+note|bill)\s+(?:no\.?\s*)?({ID_PAT})\b", re.I
)
ORIGINAL_REF_RE = re.compile(
    rf"original\s+invoice\s*(?:no\.?|number|ref(?:erence)?)?\s*[:.\-]?\s*({ID_PAT})", re.I
)
CURRENCY_LABEL_RE = re.compile(r"currency\s*[:.\-]?\s*([A-Z]{3})\b", re.I)
CURRENCY_TOKEN_RE = re.compile(r"(?<![A-Za-z])(INR|USD|EUR|GBP|₹)(?![A-Za-z])")

SUPPLIER_HEAD_RE = re.compile(r"^(?:supplier|seller|vendor|billed\s+from|sold\s+by|from)\b", re.I)
BUYER_HEAD_RE = re.compile(r"\b(?:bill\s+to|buyer|billed\s+to|ship\s+to|consignee|customer)\b", re.I)
SECTION_HEAD_RE = re.compile(
    r"^(?:supplier|seller|vendor|buyer|bill\s+to|ship\s+to|consignee|reference|description|sku|"
    r"customer|billed\s+(?:from|to)|terms|notes?)\b",
    re.I,
)
INLINE_VENDOR_RE = re.compile(r"^(?:supplier|seller|vendor|billed\s+by|sold\s+by)\s*:\s*(.+)$", re.I)
NAME_LABEL_RE = re.compile(r"^(?:legal\s+name|trade\s+name|company\s+name|name)\s*:\s*(.+)$", re.I)
ENTITY_SUFFIX_RE = re.compile(
    r"\b(?:private\s+limited|pvt\.?\s+ltd\.?|limited|ltd\.?|llp|inc\.?|corp(?:oration)?\.?|co\.|company|gmbh)\s*$",
    re.I,
)
MANUFACTURER_RE = re.compile(r"(?:manufacturer|mfr\.?|manufactured\s+by)\s*:\s*(.+)", re.I)
TOTAL_LABEL_RE = re.compile(
    r"(?:amount\s+due|grand\s+total|invoice\s+total|invoice\s+value|total\s+amount|amount\s+payable|"
    r"net\s+payable|balance\s+due|total\s+due|printed\s+total|^total\b)",
    re.I,
)
SUBTOTAL_LABEL_RE = re.compile(r"(?:sub\s*-?\s*total|net\s+taxable\s+value|total\s+taxable|taxable\s+value)", re.I)
PAGE_SUBTOTAL_RE = re.compile(r"page\s+sub\s*-?\s*total", re.I)
TAX_LABEL_RE = re.compile(r"(?:\b[ICSU]GST\b|\bGST\b|\bVAT\b|\btax\b)", re.I)
CHARGE_LABEL_RE = re.compile(
    r"\b(?:handling|freight|shipping|carriage|delivery\s+charges?|packing\s+charges?|round(?:ing)?\s*off)\b",
    re.I,
)

ROW_RE = re.compile(
    r"^(?P<desc>.*?)\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<uom>[A-Za-z]{1,6})?\s+(?:@\s*)?"
    rf"(?P<rate>{AMOUNT_PAT})\s+(?:(?P<tax>\d{{1,2}}(?:\.\d+)?)\s*%\s+)?(?P<amount>{AMOUNT_PAT})$"
)
# OCR sometimes splits the amount column away from "description qty rate"
ROW_NO_AMOUNT_RE = re.compile(rf"^(?P<desc>[A-Za-z].*?)\s+(?P<qty>\d+(?:\.\d+)?)\s+(?P<rate>{AMOUNT_PAT})$")
HEADER_WORDS_RE = re.compile(
    r"\b(?:qty/uom|qty|uom|rate|inr|taxable|amount|gst|hsn|description|unit\s+price|of\s+goods|sku)\b", re.I
)
TRAILING_CODE_RE = re.compile(r"\s(\d{4,8})$")

DOC_TYPE_RULES: Sequence[Tuple[str, re.Pattern]] = (
    ("credit_note", re.compile(r"\bcredit\s+note\b", re.I)),
    ("debit_note", re.compile(r"\bdebit\s+note\b", re.I)),
    ("receiving_record", re.compile(r"\breceiving\b|\bshipment\b|\bgoods\s+receipt\b", re.I)),
    ("invoice_register", re.compile(r"\b(?:invoice|purchase|sales)\s+register\b|\bregister\b", re.I)),
    ("invoice", re.compile(r"\binvoice\b|\bbill\s+of\s+supply\b", re.I)),
    ("agreement", re.compile(r"\bagreement\b|\bcontract\b", re.I)),
    ("registration_certificate", re.compile(r"\bregistration\b|\bcertificate\b", re.I)),
    ("notice", re.compile(r"\bnotice\b", re.I)),
)
INVOICE_LIKE_TYPES = {"invoice", "credit_note", "debit_note"}

ARITH_TOLERANCE = Decimal("1.00")


@dataclass
class InvoiceField:
    name: str
    value_text: Optional[str] = None
    value_numeric: Optional[Decimal] = None
    source: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LineItem:
    description: str
    quantity: Optional[Decimal] = None
    unit_price: Optional[Decimal] = None
    amount: Optional[Decimal] = None
    raw: str = ""
    page: Optional[int] = None
    uom: Optional[str] = None
    tax_rate: Optional[str] = None
    code: Optional[str] = None
    arithmetic_ok: Optional[bool] = None
    method: str = "row_regex"


@dataclass
class InvoiceParseResult:
    fields: List[InvoiceField] = field(default_factory=list)
    line_items: List[LineItem] = field(default_factory=list)
    page_subtotals: Dict[int, Decimal] = field(default_factory=dict)
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    document_type: str = "other"


def _to_decimal(raw: Optional[str]) -> Optional[Decimal]:
    if raw is None:
        return None
    try:
        return Decimal(raw.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None


def _clean_value(raw: str) -> str:
    """Cut an OCR/layout-merged value at the next 'Label:' (1-3 words, first capitalised)."""
    value = raw.strip().split(" | ")[0]
    colon = value.find(":")
    if colon > 0:
        words = value[:colon].split()
        value = " ".join(words)
        for n in range(1, min(3, len(words) - 1) + 1):
            if words[-n][:1].isupper():
                value = " ".join(words[:-n])
                break
    return value.strip(" |;,")[:255]


def _lines(text: str) -> List[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def _normalize_date(raw: str) -> Tuple[str, Dict[str, Any]]:
    cleaned = re.sub(r"[.,]", " ", raw).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    for fmt in ("%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(cleaned.title(), fmt).date().isoformat(), {}
        except ValueError:
            continue
    parts = re.split(r"[\/\-.]", raw)
    if len(parts) == 3:
        try:
            d, m, y = (int(p) for p in parts)
            if y < 100:
                y += 2000
            return datetime(y, m, d).date().isoformat(), {"assumed_day_first": True}
        except ValueError:
            pass
    return raw, {"unparsed": True}


def classify_document(pages: Sequence[Tuple[int, str]]) -> str:
    if not pages:
        return "other"
    lines = _lines(pages[0][1])
    # The title line decides first; the next few header lines are a fallback
    for window in (lines[:1], lines[:8]):
        text = " \n".join(window)
        for doc_type, pattern in DOC_TYPE_RULES:
            if pattern.search(text):
                return doc_type
    return "other"


def _label_amount(lines: List[str], idx: int, label_end: int) -> Optional[str]:
    """Amount on the label's line (after the label), else a bare amount on the next line."""
    found = AMOUNT_RE.findall(lines[idx][label_end:])
    if found:
        return found[-1]
    if idx + 1 < len(lines):
        m = AMOUNT_ONLY_RE.match(lines[idx + 1])
        if m:
            return m.group(1)
    return None


def _amount_label_kind(line: str) -> Tuple[Optional[str], int]:
    """Which summary amount a line labels, and where the label ends."""
    m = PAGE_SUBTOTAL_RE.search(line)
    if m:
        return "page_subtotal", m.end()
    for kind, pattern in (("total", TOTAL_LABEL_RE), ("subtotal", SUBTOTAL_LABEL_RE), ("charge", CHARGE_LABEL_RE)):
        m = pattern.search(line)
        if m:
            return kind, m.end()
    m = TAX_LABEL_RE.search(line)
    if m and not ROW_RE.match(line):
        return "tax", m.end()
    return None, 0


def _pair_split_summary(
    lines: List[str], unpaired: List[Tuple[int, str, str]]
) -> List[Tuple[str, str, str]]:
    """Pair a block of amount-less summary labels with the next run of bare amounts.

    OCR of a two-column summary box often emits all labels, then all amounts. Pairing is
    bottom-aligned (a heading such as "Tax summary" may sit above the labels) and only
    accepted when the counts line up, so unrelated numbers are never attached to labels.
    """
    blocks: List[List[Tuple[int, str, str]]] = []
    for entry in unpaired:
        if blocks and entry[0] == blocks[-1][-1][0] + 1:
            blocks[-1].append(entry)
        else:
            blocks.append([entry])

    pairs: List[Tuple[str, str, str]] = []
    for block in blocks:
        if len(block) < 2:
            continue
        run: List[str] = []
        for line in lines[block[-1][0] + 1:]:
            m = AMOUNT_ONLY_RE.match(line)
            if m:
                run.append(m.group(1))
            elif len(run) >= 2:
                break
            else:
                run = []
        if len(run) < 2 or not (len(block) - 1 <= len(run) <= len(block)):
            continue
        for (_, kind, line), amt in zip(block[len(block) - len(run):], run):
            pairs.append((kind, amt, line))
    return pairs


def _find_supplier(lines: List[str]) -> Tuple[Optional[str], Dict[str, Any]]:
    for line in lines[:30]:
        m = INLINE_VENDOR_RE.match(line)
        if m and _clean_value(m.group(1)):
            return _clean_value(m.group(1)), {"method": "inline_label", "line": line}
    for i, line in enumerate(lines[:40]):
        if not SUPPLIER_HEAD_RE.match(line):
            continue
        two_column = bool(BUYER_HEAD_RE.search(line))
        for nxt in lines[i + 1 : i + 8]:
            nm = NAME_LABEL_RE.match(nxt)
            if nm:
                return _clean_value(nm.group(1)), {"method": "section_name_label", "line": nxt}
            if BUYER_HEAD_RE.search(nxt) or SECTION_HEAD_RE.match(nxt):
                break
            if ":" in nxt or not re.search(r"[A-Za-z]{3,}", nxt):
                continue
            meta: Dict[str, Any] = {"method": "section_first_line", "line": nxt}
            if two_column:
                meta.update({"confidence": "low", "reason": "supplier and buyer headings share a row"})
            return _clean_value(nxt), meta
    for line in lines[:8]:
        if ":" not in line and ENTITY_SUFFIX_RE.search(line):
            return _clean_value(line), {"method": "entity_suffix", "line": line, "confidence": "low"}
    return None, {}


def _find_buyer(lines: List[str]) -> Optional[Tuple[str, str]]:
    for i, line in enumerate(lines[:60]):
        if not re.match(r"^(?:buyer|bill\s+to|billed\s+to|customer)\b|^buyer\s*/\s*bill\s+to", line, re.I):
            continue
        if SUPPLIER_HEAD_RE.match(line):
            continue
        for nxt in lines[i + 1 : i + 6]:
            nm = NAME_LABEL_RE.match(nxt)
            if nm:
                return _clean_value(nm.group(1)), nxt
            if SECTION_HEAD_RE.match(nxt):
                break
            if ":" not in nxt and re.search(r"[A-Za-z]{3,}", nxt):
                return _clean_value(nxt), nxt
    return None


VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
# OCR confusions resolved only where the GSTIN layout requires a digit or a letter
TO_DIGIT = {"O": "0", "D": "0", "Q": "0", "S": "5", "I": "1", "L": "1", "Z": "2", "B": "8", "G": "6"}
TO_LETTER = {"0": "O", "5": "S", "1": "I", "8": "B", "2": "Z", "6": "G"}
GSTIN_SLOTS = "DDLLLLLDDDDLXZX"  # D digit, L letter, X either, Z literal 'Z'
MAX_GSTIN_SUBSTITUTIONS = 3


def gstin_format_valid(value: str) -> bool:
    return bool(GSTIN_STRICT_RE.fullmatch(value)) and value[:2] in VALID_STATE_CODES


def normalize_gstin(raw: str) -> Optional[str]:
    """Map OCR look-alikes per GSTIN slot; only 15-char readings are considered (no guessing of
    missing or extra characters). Returns None if the result is still not a valid GSTIN."""
    token = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    if len(token) != 15:
        return None
    chars = []
    for ch, slot in zip(token, GSTIN_SLOTS):
        if slot == "D":
            ch = TO_DIGIT.get(ch, ch)
        elif slot == "L":
            ch = TO_LETTER.get(ch, ch)
        elif slot == "Z" and ch == "2":
            ch = "Z"
        chars.append(ch)
    candidate = "".join(chars)
    substitutions = sum(1 for a, b in zip(token, candidate) if a != b)
    # Only near-misses are repaired; heavier rewriting would be guessing
    if substitutions > MAX_GSTIN_SUBSTITUTIONS:
        return None
    return candidate if gstin_format_valid(candidate) else None


def best_gstin(readings: Sequence[str]) -> Tuple[str, Dict[str, Any]]:
    """Choose a GSTIN from independent readings of the same printed value."""
    unique = list(dict.fromkeys(r.upper() for r in readings if r))
    exact = [r for r in unique if gstin_format_valid(r)]
    if exact:
        return exact[0], {"method": "as_read", "format_valid": True, "readings": unique}
    votes: Dict[str, int] = {}
    for r in readings:
        n = normalize_gstin(r)
        if n:
            votes[n] = votes.get(n, 0) + 1
    if votes:
        ranked = sorted(votes.items(), key=lambda kv: -kv[1])
        meta = {
            "method": "format_normalized",
            "format_valid": True,
            "normalized": True,
            "readings": unique,
            "votes": dict(ranked),
        }
        if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
            meta["ambiguous"] = True
        return ranked[0][0], meta
    return unique[0], {"method": "unverified", "format_valid": False, "readings": unique}


def _gstin_readings(lines: List[str], hints: Dict[str, List[str]], supplier_only: bool) -> Tuple[List[str], Optional[str]]:
    readings: List[str] = []
    first_line = None
    in_supplier = not supplier_only
    for line in lines[:80]:
        if supplier_only:
            if SUPPLIER_HEAD_RE.match(line):
                in_supplier = True
            elif in_supplier and (BUYER_HEAD_RE.search(line) or SECTION_HEAD_RE.match(line)):
                in_supplier = False
        if not in_supplier:
            continue
        m = GSTIN_LABEL_RE.search(line)
        if m:
            raw = m.group(1).upper()
            readings.append(raw)
            readings.extend(hints.get(raw, []))
            first_line = first_line or line
            if not supplier_only:
                break
    return readings, first_line


def _gstin_field(
    result: "InvoiceParseResult", name: str, readings: List[str], page: int, line: Optional[str], who: str
) -> None:
    value, meta = best_gstin(readings)
    result.fields.append(
        InvoiceField(name=name, value_text=value, source={"page": page, "line": line, **meta})
    )
    if meta.get("normalized"):
        result.warnings.append(
            {
                "code": "gstin_normalized",
                "page": page,
                "message": f"{who} GSTIN read as {', '.join(meta['readings'][:3])}; normalized to {value} "
                f"using the GSTIN character layout. Verify against the source image.",
            }
        )
    elif not meta.get("format_valid"):
        result.warnings.append(
            {
                "code": "gstin_invalid_format",
                "page": page,
                "message": f"{who} GSTIN '{value}' does not match the 15-character GSTIN format; verify against the source.",
            }
        )


def parse_registration(
    page_lines: List[Tuple[int, List[str]]], hints: Dict[str, List[str]], result: "InvoiceParseResult"
) -> None:
    """Generic GST registration certificate fields (legal/trade name, GSTIN, dates)."""
    labels = {
        "legal_name": re.compile(r"legal\s+name\s*(?:of\s+business)?\s*:\s*(.+)", re.I),
        "trade_name": re.compile(r"trade\s+name\s*:\s*(.+)", re.I),
        "registration_number": re.compile(r"(?:registration|registry)\s+(?:no\.?|number)\s*:\s*(\S+)", re.I),
        "effective_date": re.compile(rf"(?:effective\s+(?:from|date)|date\s+of\s+liability)\s*:\s*({DATE_PAT})", re.I),
        "principal_activity": re.compile(r"(?:main|principal)\s+activity\s*:\s*(.+)", re.I),
    }
    found: set = set()
    for pn, lines in page_lines:
        for line in lines:
            for name, pattern in labels.items():
                if name in found:
                    continue
                m = pattern.search(line)
                if m:
                    value = m.group(1)
                    if name == "effective_date":
                        value, meta = _normalize_date(value)
                    else:
                        value = _clean_value(value)
                    if value:
                        result.fields.append(
                            InvoiceField(name=name, value_text=value, source={"page": pn, "method": "label", "line": line})
                        )
                        found.add(name)
    for pn, lines in page_lines:
        readings, line = _gstin_readings(lines, hints, supplier_only=False)
        if readings:
            _gstin_field(result, "gstin", readings, pn, line, "Registrant")
            break


def _parse_row(line: str) -> Optional[LineItem]:
    m = ROW_RE.match(line)
    if not m:
        return None
    desc = m.group("desc").strip(" |-")
    if TOTAL_LABEL_RE.search(desc) or SUBTOTAL_LABEL_RE.search(desc) or PAGE_SUBTOTAL_RE.search(desc):
        return None
    code = None
    cm = TRAILING_CODE_RE.search(" " + desc)
    if cm:
        code = cm.group(1)
        desc = desc[: len(desc) - len(code)].strip()
    if desc and not HEADER_WORDS_RE.sub("", desc).strip(" /|"):
        desc = ""
    qty = _to_decimal(m.group("qty"))
    rate = _to_decimal(m.group("rate"))
    amount = _to_decimal(m.group("amount"))
    arithmetic_ok = None
    if qty is not None and rate is not None and amount is not None:
        arithmetic_ok = (qty * rate - amount).copy_abs() <= ARITH_TOLERANCE
        if not arithmetic_ok:
            # Quantity likely misread (OCR); keep the printed amount, drop the unreliable qty
            qty = None
    return LineItem(
        description=desc,
        quantity=qty,
        unit_price=rate,
        amount=amount,
        raw=line,
        uom=m.group("uom"),
        tax_rate=m.group("tax"),
        code=code,
        arithmetic_ok=arithmetic_ok,
    )


def _realign_split_rows(lines: List[str]) -> List[LineItem]:
    """Rows 'desc qty rate' followed later by an 'Amount' column of the same length."""
    pending: List[Tuple[str, Decimal, Decimal, str]] = []
    for i, line in enumerate(lines):
        m = ROW_NO_AMOUNT_RE.match(line)
        if m and not HEADER_WORDS_RE.fullmatch(m.group("desc").strip()):
            pending.append((m.group("desc").strip(), _to_decimal(m.group("qty")), _to_decimal(m.group("rate")), line))
            continue
        if pending and re.fullmatch(r"amount(?:\s+\w+)?", line, re.I):
            amounts: List[str] = []
            for nxt in lines[i + 1 :]:
                am = AMOUNT_ONLY_RE.match(nxt)
                if not am:
                    break
                amounts.append(am.group(1))
            if len(amounts) < len(pending):
                return []
            items = []
            for (desc, qty, rate, raw), amt_raw in zip(pending, amounts):
                amt = _to_decimal(amt_raw)
                ok = qty is not None and rate is not None and amt is not None and (
                    (qty * rate - amt).copy_abs() <= ARITH_TOLERANCE
                )
                if not ok:
                    return []
                items.append(
                    LineItem(
                        description=desc,
                        quantity=qty,
                        unit_price=rate,
                        amount=amt,
                        raw=f"{raw} | {amt_raw}",
                        arithmetic_ok=True,
                        method="ocr_column_realign",
                    )
                )
            return items
    return []


def parse_invoice_document(
    pages: Sequence[Tuple], identifier_rereads: Optional[Dict[str, List[str]]] = None
) -> InvoiceParseResult:
    """Parse an invoice-like document.

    pages: (page_number, layout_text) or (page_number, layout_text, reading_text). Layout text
    keeps table rows on one line (used for rows and amounts); reading text keeps column blocks
    apart (preferred for header fields such as supplier and buyer).
    identifier_rereads: {first OCR token: [independent re-reads]} for labelled identifiers.
    """
    hints = identifier_rereads or {}
    pages = [(p[0], p[1] or "", p[2] if len(p) > 2 and p[2] else p[1] or "") for p in pages]
    result = InvoiceParseResult(document_type=classify_document([(pn, rt) for pn, _, rt in pages]))
    result.fields.append(
        InvoiceField(name="document_type", value_text=result.document_type, source={"method": "title_keywords"})
    )
    page_lines = [(pn, _lines(layout)) for pn, layout, _ in pages]
    if result.document_type == "registration_certificate":
        parse_registration(page_lines, hints, result)
        return result
    if result.document_type not in INVOICE_LIKE_TYPES:
        return result

    header_candidates = []
    for pn, layout, reading in pages:
        header_candidates.append((pn, _lines(reading)))
        if reading != layout:
            header_candidates.append((pn, _lines(layout)))

    def first(fn) -> None:
        for pn, lines in header_candidates:
            if fn(pn, lines):
                return

    def add(name: str, value_text: Optional[str], page: int, numeric: Optional[Decimal] = None, **source):
        result.fields.append(
            InvoiceField(name=name, value_text=value_text, value_numeric=numeric, source={"page": page, **source})
        )

    def invoice_number(pn: int, lines: List[str]) -> bool:
        for line in lines:
            m = INVOICE_NO_LABEL_RE.search(line)
            if m:
                add("invoice_number", m.group(1).strip("/-"), pn, method="label", line=line)
                return True
        for line in lines[:3]:
            m = TITLE_ID_RE.match(line)
            if m:
                add("invoice_number", m.group(1).strip("/-"), pn, method="title", line=line)
                return True
        return False

    def invoice_date(pn: int, lines: List[str]) -> bool:
        for line in lines:
            m = DATE_LABEL_RE.search(line)
            if m:
                iso, meta = _normalize_date(m.group(1))
                add("invoice_date", iso, pn, method="label", raw=m.group(1), line=line, **meta)
                return True
        for line in lines[:4]:
            m = DATE_TOKEN_RE.search(line)
            if m:
                iso, meta = _normalize_date(m.group(1))
                add("invoice_date", iso, pn, method="header_line", raw=m.group(1), line=line, **meta)
                return True
        return False

    def currency(pn: int, lines: List[str]) -> bool:
        joined = "\n".join(lines)
        m = CURRENCY_LABEL_RE.search(joined)
        if m:
            add("currency", m.group(1).upper(), pn, method="label")
            return True
        m = CURRENCY_TOKEN_RE.search(joined)
        if m:
            add("currency", "INR" if m.group(1) == "₹" else m.group(1), pn, method="token")
            return True
        return False

    def vendor(pn: int, lines: List[str]) -> bool:
        name, meta = _find_supplier(lines)
        if not name:
            return False
        add("vendor", name, pn, **meta)
        if meta.get("confidence") == "low":
            result.warnings.append(
                {
                    "code": "ambiguous_vendor",
                    "page": pn,
                    "message": f"Vendor read as '{name}' from a two-column header; supplier and buyer may be merged.",
                }
            )
        return True

    def buyer(pn: int, lines: List[str]) -> bool:
        found = _find_buyer(lines)
        if not found:
            return False
        add("buyer", found[0], pn, method="buyer_block", line=found[1])
        return True

    def manufacturer(pn: int, lines: List[str]) -> bool:
        for line in lines:
            m = MANUFACTURER_RE.search(line)
            if m and _clean_value(m.group(1)):
                add("manufacturer", _clean_value(m.group(1)), pn, method="label", line=line)
                return True
        return False

    def original_reference(pn: int, lines: List[str]) -> bool:
        for line in lines:
            m = ORIGINAL_REF_RE.search(line)
            if m:
                add("original_invoice_reference", m.group(1), pn, method="label", line=line)
                return True
        return False

    for fn in (invoice_number, invoice_date, currency, vendor, buyer, manufacturer, original_reference):
        first(fn)

    # Supplier details repeat on continuation pages; every reading is evidence for the GSTIN
    gstin_readings: List[str] = []
    gstin_page, gstin_line = None, None
    for pn, lines in header_candidates:
        readings, line = _gstin_readings(lines, hints, supplier_only=True)
        if readings and gstin_page is None:
            gstin_page, gstin_line = pn, line
        gstin_readings.extend(readings)
    if gstin_readings:
        _gstin_field(result, "vendor_gstin", gstin_readings, gstin_page, gstin_line, "Supplier")

    # Amount labels: last occurrence wins for document totals (summary is usually on the last page)
    totals: Dict[str, Tuple[str, int, str, str]] = {}
    taxes: List[Tuple[str, int, str]] = []
    charges: List[Tuple[str, int, str]] = []

    def record(kind: str, amt: str, pn: int, line: str, method: str) -> None:
        if kind == "page_subtotal":
            result.page_subtotals[pn] = _to_decimal(amt)
        elif kind in ("total", "subtotal"):
            totals[kind] = (amt, pn, line, method)
        elif kind == "charge":
            charges.append((amt, pn, line))
        else:
            taxes.append((amt, pn, line))

    for pn, lines in page_lines:
        unpaired: List[Tuple[int, str, str]] = []  # (line index, kind, line)
        for idx, line in enumerate(lines):
            if GSTIN_LABEL_RE.search(line):
                continue
            kind, end = _amount_label_kind(line)
            if not kind:
                continue
            amt = _label_amount(lines, idx, end)
            if amt:
                record(kind, amt, pn, line, "label_scan")
            else:
                unpaired.append((idx, kind, line))
        for kind, amt, line in _pair_split_summary(lines, unpaired):
            record(kind, amt, pn, line, "split_column_pairing")
            result.warnings.append(
                {"code": "summary_values_paired_by_position", "page": pn,
                 "message": f"'{line}' was paired with {amt} by position because OCR split the label "
                            "and amount columns; verify against the page image."}
            )

    for key in ("subtotal", "total"):
        if key in totals:
            amt, pn, line, method = totals[key]
            add(key, amt, pn, numeric=_to_decimal(amt), method=method, line=line)
    if taxes:
        tax_sum = sum((_to_decimal(a) for a, _, _ in taxes), Decimal("0"))
        add("tax_total", str(tax_sum), taxes[-1][1], numeric=tax_sum, method="label_scan",
            lines=[ln for _, _, ln in taxes])
    if charges:
        charge_sum = sum((_to_decimal(a) for a, _, _ in charges), Decimal("0"))
        add("other_charges", str(charge_sum), charges[-1][1], numeric=charge_sum, method="label_scan",
            lines=[ln for _, _, ln in charges])
    if "total" not in totals:
        result.warnings.append(
            {"code": "total_not_found", "page": None,
             "message": "No labelled invoice total was found; total left empty rather than inferred."}
        )

    for pn, lines in page_lines:
        page_items = []
        for line in lines:
            item = _parse_row(line)
            if item:
                item.page = pn
                page_items.append(item)
        if not page_items:
            page_items = _realign_split_rows(lines)
            for item in page_items:
                item.page = pn
        result.line_items.extend(page_items)

    return result


def parse_invoice_text(text: str, page_number: int = 1) -> InvoiceParseResult:
    """Single-page convenience wrapper; classification is skipped so any text is parsed."""
    pages = [(page_number, text)]
    result = parse_invoice_document([(page_number, "Invoice\n" + text)])
    result.fields = [f for f in result.fields if f.name != "document_type"]
    for f in result.fields:
        f.source["page"] = page_number
    if not any(f.name in ("vendor_gstin", "gstin") for f in result.fields):
        gstins = GSTIN_RE.findall(pages[0][1])
        if gstins:
            result.fields.append(
                InvoiceField(name="gstin", value_text=gstins[0].upper(), source={"page": page_number, "method": "regex"})
            )
    return result
