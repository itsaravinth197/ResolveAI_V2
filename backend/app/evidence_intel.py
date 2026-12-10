"""Evidence intelligence: deterministic extraction with provenance, classification, duplicate and conflict detection.

Rules this module follows:
* Every fact carries its source: document id, page number (1-based) and line number, plus the exact snippet.
* Nothing is inferred that is not literally present in the text. Classification is a keyword score, labelled as
  a heuristic, and never overrides the document kind a person chose.
* Conflicts are reported, not resolved. The investigation agents and a human reviewer decide what they mean.
"""
from __future__ import annotations
import re
from datetime import datetime

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

PATTERNS = {
    "order_id": re.compile(r"\bORD-[A-Z0-9]{3,}\b"),
    "txn_id": re.compile(r"\b(?:TXN|UTR|PAY)-[A-Z0-9]{4,}\b"),
    "tracking_id": re.compile(r"\b(?:AWB|TRK)-[A-Z0-9]{3,}\b"),
    "settlement_id": re.compile(r"\bSET-[A-Z0-9]{3,}\b"),
    "amount": re.compile(r"(?:₹|Rs\.?|INR)\s?([\d,]+(?:\.\d{1,2})?)", re.I),
    "date_iso": re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?\b"),
    "date_dmy": re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b"),
    "date_text": re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+(\d{4})\b", re.I),
    "serial": re.compile(r"serial(?:\s*(?:number|no\.?))?\s*[:#]?\s*([A-Z0-9-]{5,})", re.I),
}

# keyword signatures per document kind; score = matched keywords. Heuristic, shown to the user as such.
SIGNATURES = {
    "invoice": ["invoice", "tax invoice", "gstin", "bill to", "invoice no", "subtotal", "hsn"],
    "bank_statement": ["bank statement", "account statement", "debit", "credit", "closing balance", "narration", "upi/"],
    "gateway_statement": ["settlement", "payment gateway", "merchant", "captured", "settlement id", "payout"],
    "courier_report": ["courier", "investigation", "consignment", "awb", "delivery agent", "gps", "hub"],
    "delivery_proof": ["proof of delivery", "pod", "received by", "otp verified", "recipient signature", "delivered to"],
    "dispatch_proof": ["manifest", "dispatch", "pickup", "handed over", "airway bill", "shipped on"],
    "policy": ["policy", "clause", "refund", "return window", "eligible", "terms"],
    "other": [],
}
TYPE_LABEL = {"order_id": "Order ID", "txn_id": "Transaction ID", "tracking_id": "Tracking ID", "settlement_id": "Settlement ID",
              "amount": "Amount", "date": "Date", "serial": "Serial number"}

# documents a well-evidenced case of each dispute type normally contains
EXPECTED_DOCS = {
    "not_delivered": [("invoice", "Invoice or order confirmation"), ("delivery_proof", "Proof of delivery (OTP / signature / photo)"),
                      ("courier_report", "Courier investigation report")],
    "duplicate_payment": [("bank_statement", "Customer bank or card statement"), ("gateway_statement", "Gateway settlement report")],
    "not_dispatched": [("invoice", "Invoice or order confirmation"), ("dispatch_proof", "Dispatch manifest or airway bill")],
    "damaged": [("customer_photo", "Customer photographs"), ("seller_photo", "Seller pre-dispatch photographs"), ("invoice", "Invoice")],
    "refund_rejected": [("policy", "Refund / return policy"), ("customer_photo", "Customer photographs"), ("invoice", "Invoice")],
}


def _iso(y, m, d, hh=None, mm=None) -> str | None:
    try:
        dt = datetime(int(y), int(m), int(d), int(hh or 0), int(mm or 0))
    except ValueError:
        return None  # e.g. 2026-02-31: not a real date, so not extracted
    return dt.strftime("%Y-%m-%dT%H:%M") if hh is not None else dt.strftime("%Y-%m-%d")


def extract_facts(pages: list[str], doc_id: str = "", filename: str = "") -> list[dict]:
    """Return every recognised fact with page/line provenance. Pure function; no I/O."""
    facts = []

    def add(ftype, value, normalized, page, line_no, line):
        facts.append(dict(type=ftype, label=TYPE_LABEL.get(ftype, ftype), value=value, normalized=normalized,
                          source=dict(document_id=doc_id, filename=filename, page=page, line=line_no, snippet=line.strip()[:160])))

    for p_no, page in enumerate(pages, 1):
        for l_no, line in enumerate(page.splitlines(), 1):
            if not line.strip():
                continue
            for key in ("order_id", "txn_id", "tracking_id", "settlement_id"):
                for m in PATTERNS[key].finditer(line):
                    add(key, m.group(0), m.group(0).upper(), p_no, l_no, line)
            for m in PATTERNS["amount"].finditer(line):
                raw = m.group(1).replace(",", "")
                try:
                    add("amount", m.group(0).strip(), round(float(raw), 2), p_no, l_no, line)
                except ValueError:
                    pass
            for m in PATTERNS["date_iso"].finditer(line):
                n = _iso(*m.groups())
                if n: add("date", m.group(0), n, p_no, l_no, line)
            for m in PATTERNS["date_dmy"].finditer(line):
                n = _iso(m.group(3), m.group(2), m.group(1))  # Indian convention: day/month/year
                if n: add("date", m.group(0), n, p_no, l_no, line)
            for m in PATTERNS["date_text"].finditer(line):
                n = _iso(m.group(3), MONTHS[m.group(2)[:3].lower()], m.group(1))
                if n: add("date", m.group(0), n, p_no, l_no, line)
            for m in PATTERNS["serial"].finditer(line):
                add("serial", m.group(1), m.group(1).upper(), p_no, l_no, line)
    return facts


def classify(text: str, filename: str = "") -> dict:
    t = (text or "").lower() + " " + (filename or "").lower().replace("_", " ")
    scores = {k: [w for w in words if w in t] for k, words in SIGNATURES.items() if words}
    best = max(scores, key=lambda k: len(scores[k])) if scores else "other"
    hits = scores.get(best, [])
    if not hits:
        return dict(kind="other", matched=[], strength="none", method="keyword heuristic")
    strength = "strong" if len(hits) >= 3 else "moderate" if len(hits) == 2 else "weak"
    return dict(kind=best, matched=hits, strength=strength, method="keyword heuristic (not a probability)")


def _shingles(text: str, k: int = 5) -> set:
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {" ".join(toks[i:i + k]) for i in range(max(0, len(toks) - k + 1))}


def similarity(a: str, b: str) -> float:
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def find_duplicates(docs: list[dict], threshold: float = 0.9) -> list[dict]:
    out = []
    for i, a in enumerate(docs):
        for b in docs[i + 1:]:
            if a.get("sha256") and a.get("sha256") == b.get("sha256"):
                out.append(dict(kind="exact", documents=[a["id"], b["id"]], filenames=[a["filename"], b["filename"]], similarity=1.0,
                                detail="Byte-identical files (same SHA-256)."))
                continue
            s = similarity(a.get("text", ""), b.get("text", ""))
            if s >= threshold:
                out.append(dict(kind="near", documents=[a["id"], b["id"]], filenames=[a["filename"], b["filename"]], similarity=round(s, 3),
                                detail=f"Text overlap {s:.0%} (5-word shingle Jaccard). Possibly the same document re-submitted."))
    return out


def _facts_of(doc: dict) -> list[dict]:
    return ((doc.get("extracted") or {}).get("facts")) or []


def find_conflicts(case: dict, docs: list[dict]) -> list[dict]:
    """Document-level conflicts NOT already raised by the Consistency Agent.

    The agent itself turns order-ID mismatches, unknown transaction IDs and invoice-vs-order amounts into
    contradictions that affect the decision (see attach_provenance for their page/line sources). This adds
    tracking-number mismatches, statement amounts and invoice-vs-statement disagreements."""
    out = []
    order = case.get("order", {})
    oid = order.get("order_id", "")
    amount = float(order.get("amount") or 0)
    pays = case.get("payments", [])
    known_amounts = {round(amount, 2)} | {round(float(p.get("amount") or 0), 2) for p in pays}
    known_txns = {p.get("txn_id") for p in pays}
    tracking = (case.get("delivery") or {}).get("tracking_id")

    def add(code, title, detail, sources, severity="medium"):
        out.append(dict(id=f"DC-{len(out) + 1}", code=code, title=title, detail=detail, severity=severity, sources=sources))

    for d in docs:
        if d.get("kind") == "policy":
            continue
        facts = _facts_of(d)
        for f in facts:
            if f["type"] == "tracking_id" and tracking and f["normalized"] != tracking:
                add("tracking_mismatch", "Tracking number differs",
                    f"{d['filename']} shows {f['value']}; the delivery record shows {tracking}.", [f["source"]], "high")
        if d.get("kind") in ("bank_statement", "gateway_statement"):
            amts = [f for f in facts if f["type"] == "amount"]
            if amts and not any(f["normalized"] in known_amounts for f in amts):
                add("amount_mismatch", "No amount in the statement matches the order or payments",
                    f"{d['filename']} lists {', '.join(sorted({f['value'] for f in amts}))}; the order is ₹{amount:,.0f}.", [a["source"] for a in amts[:3]], "high")
    # invoice vs bank/gateway: the largest amount on each should agree
    inv = [d for d in docs if d.get("kind") == "invoice"]
    pay_docs = [d for d in docs if d.get("kind") in ("bank_statement", "gateway_statement")]
    for a in inv:
        ia = {f["normalized"] for f in _facts_of(a) if f["type"] == "amount"}
        for b in pay_docs:
            ba = {f["normalized"] for f in _facts_of(b) if f["type"] == "amount"}
            if ia and ba and not ia & ba:
                add("cross_document_amount", "Invoice and payment document disagree on amount",
                    f"{a['filename']} amounts {sorted(ia)} share no value with {b['filename']} amounts {sorted(ba)}.",
                    [f["source"] for f in _facts_of(a) if f["type"] == "amount"][:2] + [f["source"] for f in _facts_of(b) if f["type"] == "amount"][:2], "high")
    return out


def missing_documents(primary: str, docs: list[dict], pool_types: set[str]) -> list[dict]:
    have = {d.get("kind") for d in docs}
    alias = {"customer_photo": "customer_photo", "seller_photo": "seller_pre_dispatch_photo", "delivery_proof": "delivery_otp",
             "dispatch_proof": "seller_dispatch_proof", "courier_report": "courier_report", "bank_statement": "bank_statement",
             "gateway_statement": "settlement_report"}
    out = []
    for kind, label in EXPECTED_DOCS.get(primary, []):
        if kind in have or alias.get(kind) in pool_types:
            continue
        out.append(dict(kind=kind, label=label, reason=f"Commonly needed for a '{primary.replace('_', ' ')}' dispute; none uploaded or recorded."))
    return out


def analyze(case: dict, docs: list[dict], primary: str, pool_types: set[str]) -> dict:
    facts = [f for d in docs for f in _facts_of(d)]
    return dict(documents=len(docs), facts=len(facts), duplicates=find_duplicates(docs), conflicts=find_conflicts(case, docs),
                missing=missing_documents(primary, docs, pool_types),
                method=("Deterministic pattern extraction with page/line provenance. Conflicts compare document identifiers and amounts "
                        "with the case record and with each other. Document-level conflicts are flagged for the reviewer; in this "
                        "version they do not change the rule-based outcome."))


def attach_provenance(contradictions: list[dict], docs: list[dict]) -> None:
    """Give agent contradictions that cite a document the page/line where the disputed value appears."""
    by_id = {d["id"]: d for d in docs}
    for c in contradictions:
        srcs = []
        for ref in c.get("refs", []):
            if not ref.startswith("DOC:") or ref[4:] not in by_id:
                continue
            values = {str(v).upper() for side in c.get("between", []) for v in side[1:2]}
            for f in _facts_of(by_id[ref[4:]]):
                shown = str(f["value"]).upper()
                if shown in values or str(f["normalized"]).upper() in values or (c.get("type") == "amount_mismatch" and f["type"] == "amount"):
                    srcs.append(f["source"])
        if srcs:
            c["provenance"] = srcs[:5]
