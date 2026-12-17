"""End-to-end smoke test against a running Practice Desk API (seeded demo data).

Usage:
    python scripts/smoke_test.py [--base http://127.0.0.1:8000] [--out evaluation/evidence/smoke_results.json]

Requires the demo seed (scripts/seed_demo.py) and the fixture import (scripts/import_fixtures.py),
and DEMO_PASSWORD in the environment or .env. Expected values in this file are evaluation
assertions only; the application never sees them.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
NOT_FOUND = "Not found in the indexed documents."
results: list[dict] = []


def load_env() -> None:
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": detail[:600]})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail[:220]}" if detail else ""))
    return ok


def login(base: str, email: str) -> httpx.Client:
    c = httpx.Client(base_url=base, timeout=120)
    r = c.post("/api/auth/login", json={"email": email, "password": os.environ["DEMO_PASSWORD"]})
    r.raise_for_status()
    return c


def ids(c: httpx.Client) -> dict:
    out = {}
    for firm in c.get("/api/firms").json():
        out[firm["name"]] = firm["id"]
        for cl in c.get(f"/api/firms/{firm['id']}/clients").json():
            out[cl["name"]] = cl["id"]
    return out


def ask(c: httpx.Client, firm: str, client: str, q: str) -> dict:
    r = c.post(f"/api/firms/{firm}/clients/{client}/chat", json={"question": q, "scope": "all"})
    r.raise_for_status()
    return r.json()


def docs_by_name(c: httpx.Client, firm: str, client: str) -> dict:
    return {d["original_filename"]: d for d in c.get(f"/api/firms/{firm}/clients/{client}/documents").json()}


def wait_status(c: httpx.Client, doc_id: str, targets: set[str], timeout: float = 180) -> dict:
    deadline = time.time() + timeout
    doc = {}
    while time.time() < deadline:
        doc = c.get(f"/api/documents/{doc_id}").json()
        if doc.get("status") in targets:
            return doc
        time.sleep(1.5)
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "evidence" / "smoke_results.json"))
    args = ap.parse_args()
    load_env()
    base = args.base

    check("health", httpx.get(f"{base}/api/health").json().get("status") == "ok")
    anon = httpx.Client(base_url=base)
    check("unauthenticated request rejected", anon.get("/api/firms").status_code == 401)

    owner_a = login(base, "owner_a@demo.practicedesk.local")
    owner_b = login(base, "owner_b@demo.practicedesk.local")
    acct_meridian = login(base, "acct_meridian@demo.practicedesk.local")
    client_juniper = login(base, "client_juniper@demo.practicedesk.local")
    a, b = ids(owner_a), ids(owner_b)
    firm_a, firm_b = a["Harbour Ledger Associates"], b["Northline Practice Group"]
    juniper, meridian, ocr_lab, cedar = a["Juniper Transit"], a["Meridian Venue Works"], a["OCR And Recovery Lab"], b["Cedar Fulfilment"]

    # ---- Scenario A: Juniper ----
    res = ask(owner_a, firm_a, juniper, "Who supplied our steel stock, timber and safety shoes? What GSTIN is listed for the timber supplier?")
    ans = res["content"]
    check(
        "Juniper: three suppliers mapped to items",
        all(s in ans for s in ("Northforge Steelworks", "Cedarline Timber Company", "Dockstep Industrial Footwear")),
        ans,
    )
    check("Juniper: manufacturer distractor not reported as supplier", "Lockstep Footwear Works as manufacturer" in ans, ans)
    check("Juniper: timber GSTIN with OCR caveat", "05DEMOX0205T1ZX" in ans and "verify" in ans, ans)
    check("Juniper: citations present", len(res["citations"]) >= 3, f"{len(res['citations'])} citations")
    juniper_citation = res["citations"][0]["id"] if res["citations"] else None

    # ---- Scenario B: Meridian ----
    res = ask(owner_a, firm_a, meridian, "Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer? Cite the supplier's bill and the manufacturer's registration separately.")
    ans = res["content"]
    cited_files = {c["document_filename"] for c in res["citations"]}
    check("Meridian: distributor as supplier", "Rivetlane Metals Distribution" in ans, ans)
    check("Meridian: manufacturer named", "Arcbeam Rolling Works" in ans, ans)
    check("Meridian: manufacturer GSTIN from registration", "05DEMOX0105A1ZX" in ans and "registration" in ans.lower(), ans)
    check(
        "Meridian: bill and registration cited separately",
        {"01_steel_distributor_invoice.pdf", "03_manufacturer_registration_scan.pdf"} <= cited_files,
        str(cited_files),
    )

    # ---- Scenario C: Cedar ----
    res = ask(owner_b, firm_b, cedar, "What is the claim deadline for a delayed temperature-controlled shipment? Does the service notice state a different deadline, or does the agreement supply it?")
    ans = res["content"]
    pages = {(c["document_filename"], c["page"]) for c in res["citations"]}
    check("Cedar: 14 calendar days", ans.startswith("Deadline: 14 calendar days"), ans)
    check("Cedar: override of general 30-day rule surfaced", "overrides" in ans and "30" in ans, ans)
    check("Cedar: notice does not set its own deadline", "01_cold_chain_service_notice.pdf does not set a different deadline" in ans, ans)
    check("Cedar: agreement page 13 cited", ("02_vendor_agreement_24_pages.pdf", 13) in pages, str(sorted(pages)))

    # ---- Unsupported question + cache ----
    q = "What is the IBAN for the supplier's bank account?"
    r1 = ask(owner_a, firm_a, juniper, q)
    r2 = ask(owner_a, firm_a, juniper, q)
    check("unsupported question returns exact not-found", r1["content"] == NOT_FOUND and not r1["citations"], r1["content"])
    check("repeat question served from retrieval cache", r1["cache_status"] in {"MISS", "HIT"} and r2["cache_status"] == "HIT", f"{r1['cache_status']} -> {r2['cache_status']} (first is HIT when the API cache is warm from a previous run)")

    # ---- Tenancy and authorization ----
    jdocs = docs_by_name(owner_a, firm_a, juniper)
    steel = jdocs["01_steel_tax_invoice.pdf"]
    for label, path in [
        ("documents list", f"/api/firms/{firm_a}/clients/{juniper}/documents"),
        ("document detail", f"/api/documents/{steel['id']}"),
        ("original download", f"/api/documents/{steel['id']}/download"),
        ("extraction", f"/api/documents/{steel['id']}/extraction"),
        ("JSON export", f"/api/documents/{steel['id']}/export"),
        ("page preview", f"/api/documents/{steel['id']}/pages/1/preview"),
        ("chat sessions", f"/api/firms/{firm_a}/clients/{juniper}/chat/sessions"),
    ]:
        code = owner_b.get(path).status_code
        check(f"cross-firm {label} denied", code in (403, 404), f"HTTP {code}")
    if juniper_citation:
        code = owner_b.get(f"/api/citations/{juniper_citation}").status_code
        check("cross-firm citation link denied", code in (403, 404), f"HTTP {code}")
    code = owner_b.post(f"/api/firms/{firm_a}/clients/{juniper}/chat", json={"question": "suppliers?"}).status_code
    check("cross-firm chat denied", code == 403, f"HTTP {code}")
    code = acct_meridian.get(f"/api/firms/{firm_a}/clients/{juniper}/documents").status_code
    check("unassigned accountant denied (same firm)", code == 403, f"HTTP {code}")
    code = acct_meridian.get(f"/api/documents/{steel['id']}").status_code
    check("unassigned accountant denied document by id", code == 403, f"HTTP {code}")
    code = client_juniper.get(f"/api/firms/{firm_a}/clients/{meridian}/documents").status_code
    check("client user limited to own workspace", code == 403, f"HTTP {code}")
    code = client_juniper.get(f"/api/firms/{firm_a}/members").status_code
    check("client user cannot list firm staff", code == 403, f"HTTP {code}")
    visible = [c["name"] for c in client_juniper.get(f"/api/firms/{firm_a}/clients").json()]
    check("client user sees only own client", visible == ["Juniper Transit"], str(visible))
    newbie = httpx.Client(base_url=base)
    email = f"signup-{uuid.uuid4().hex[:6]}@example.com"
    newbie.post("/api/auth/register", json={"email": email, "password": "password-123", "full_name": "New"})
    check("sign-up grants no firm access", newbie.get("/api/firms").json() == [] and newbie.get(f"/api/firms/{firm_a}/clients").status_code == 403)

    # ---- Inspector and extraction quality ----
    ex = owner_a.get(f"/api/documents/{steel['id']}/extraction").json()
    fields = {f["name"]: f["value"] for f in ex["fields"]}
    check(
        "steel invoice fields",
        fields.get("vendor") == "Northforge Steelworks" and fields.get("invoice_number") == "NST-441"
        and fields.get("total") == "112,406.80" and fields.get("currency") == "INR" and fields.get("invoice_date") == "2026-12-02",
        json.dumps({k: fields.get(k) for k in ("vendor", "invoice_number", "invoice_date", "currency", "total")}),
    )
    check("steel invoice line items", len(ex["line_items"]) == 30 and ex["line_items"][0]["quantity"] == "45", f"{len(ex['line_items'])} items")
    check("steel invoice reconciles", ex["reconciliation"]["status"] == "ok", json.dumps(ex["reconciliation"]["checks"]))
    check("transcription per page", [p["page"] for p in ex["transcription"]] == [1, 2])
    odocs = docs_by_name(owner_a, firm_a, ocr_lab)
    scan = owner_a.get(f"/api/documents/{odocs['03_scanned_invoice.png']['id']}/extraction").json()
    check("scanned invoice total mismatch flagged, not corrected",
          scan["reconciliation"]["status"] == "mismatch" and any(w["code"] == "reconciliation_mismatch" for w in scan["warnings"])
          and {f["name"]: f["value"] for f in scan["fields"]}.get("total") == "3,250.00",
          json.dumps(scan["reconciliation"]["checks"]))
    timber = owner_a.get(f"/api/documents/{jdocs['02_timber_handwritten_scan.pdf']['id']}/extraction").json()
    check("handwritten scan: uncertain regions flagged", any(w["code"] == "uncertain_ocr" for w in timber["warnings"]))
    timber_fields = {f["name"]: f["value"] for f in timber["fields"]}
    timber_bad = [c for c in timber["reconciliation"]["checks"] if c["status"] == "mismatch"]
    check("handwritten scan: printed amount due vs subtotal + tax mismatch flagged, value untouched",
          timber_fields.get("total") == "273,877.48" and timber_bad
          and timber_bad[0]["check"] == "subtotal_plus_tax_and_charges_vs_total" and timber_bad[0]["difference"] == "75.00"
          and any(w["code"] == "summary_values_paired_by_position" for w in timber["warnings"]),
          json.dumps(timber["reconciliation"]["checks"]))
    page_only = owner_a.get(f"/api/documents/{odocs['timber_invoice_handwritten_page.png']['id']}/extraction").json()
    check("single scanned page without a total: total empty, reconciliation partial",
          "total" not in {f["name"] for f in page_only["fields"]} and page_only["reconciliation"]["status"] == "partial",
          page_only["reconciliation"]["status"])
    exp = owner_a.get(f"/api/documents/{steel['id']}/export")
    check("JSON export", exp.status_code == 200 and exp.json()["coordinate_system"]["origin"] == "top-left")
    prev = owner_a.get(f"/api/documents/{steel['id']}/pages/1/preview")
    check("page preview image", prev.status_code == 200 and prev.headers["content-type"] == "image/png")
    if juniper_citation:
        cd = owner_a.get(f"/api/citations/{juniper_citation}").json()
        check("citation detail has page, passage, normalized box", cd.get("page") and cd.get("passage") and (cd.get("bbox") or {}).get("normalized"), json.dumps({k: cd.get(k) for k in ("page", "document_filename")}))

    # ---- Upload validation, dedup, failure + retry ----
    fixture_dir = ROOT / "fixtures"
    sample = next(fixture_dir.rglob("01_text_invoice.pdf"), None)
    if sample:
        r = owner_a.post(f"/api/firms/{firm_a}/clients/{ocr_lab}/documents", files=[("files", (sample.name, sample.read_bytes(), "application/pdf"))])
        body = r.json()
        check("duplicate upload deduplicated in workspace", r.status_code == 200 and body["documents"] and body["documents"][0]["deduplicated"], json.dumps(body)[:200])
    r = owner_a.post(f"/api/firms/{firm_a}/clients/{ocr_lab}/documents", files=[("files", ("notes.txt", b"hello", "text/plain"))])
    check("unsupported file type rejected clearly", r.status_code == 200 and r.json()["errors"] and not r.json()["documents"], json.dumps(r.json())[:200])
    corrupted = odocs.get("corrupted_invoice_expected_failure.pdf")
    if corrupted:
        check("corrupted PDF failed at extraction", corrupted["status"] == "failed" and corrupted["failure_stage"] == "extraction",
              f"{corrupted['status']} / {corrupted['failure_stage']} / {corrupted.get('error_message')}")

    synth = odocs.get("synthetic_harbor_invoice.pdf")
    if synth is None:
        synth_path = ROOT / "evaluation" / "evidence" / "synthetic_harbor_invoice.pdf"
        r = owner_a.post(f"/api/firms/{firm_a}/clients/{ocr_lab}/documents",
                         files=[("files", (synth_path.name, synth_path.read_bytes(), "application/pdf"))])
        synth = wait_status(owner_a, r.json()["documents"][0]["id"], {"ready", "failed"})
    inj = owner_a.post("/api/admin/test/fail-inject", json={"document_id": synth["id"], "failure_stage": "indexing"})
    after = owner_a.get(f"/api/documents/{synth['id']}").json()
    check("failure injection marks indexing failure", inj.status_code == 200 and after["status"] == "failed" and after["failure_stage"] == "indexing", f"{after['status']} / {after['failure_stage']}")
    r = owner_a.post(f"/api/documents/{synth['id']}/retry")
    check("retry accepted for failed document", r.status_code == 200 and r.json()["status"] == "queued", f"HTTP {r.status_code}")
    r2 = owner_a.post(f"/api/documents/{synth['id']}/retry")
    check("duplicate retry rejected while queued", r2.status_code == 409, f"HTTP {r2.status_code}")
    q_total = "What is the total for invoice HQ-9088?"
    q_during = ask(owner_a, firm_a, ocr_lab, q_total)
    check("chat answers while a document is processing, excluding it", q_during.get("content") == NOT_FOUND, q_during.get("content", "")[:160])
    done = wait_status(owner_a, synth["id"], {"ready", "failed"})
    check("retried document returns to Ready", done.get("status") == "ready", done.get("status", ""))
    q_after = ask(owner_a, firm_a, ocr_lab, q_total)
    check("invoice total answered from fields once Ready (new index revision)",
          "9782.20" in q_after["content"] and q_after["cache_status"] == "MISS" and q_after["citations"],
          q_after["content"][:200])

    metrics = owner_a.get("/api/metrics")
    check("metrics endpoint (development mode)", metrics.status_code == 200, metrics.text[:160])
    anon_metrics = anon.get("/api/metrics")
    check("metrics require authentication", anon_metrics.status_code == 401, f"HTTP {anon_metrics.status_code}")

    passed = sum(r["result"] == "PASS" for r in results)
    print(f"\n{passed}/{len(results)} checks passed")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"run_at": datetime.now(timezone.utc).isoformat(), "base": base, "passed": passed, "total": len(results), "results": results}, indent=2),
        encoding="utf-8",
    )
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
