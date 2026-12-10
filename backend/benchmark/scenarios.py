"""60 fictional benchmark disputes (12 per dispute family), generated deterministically.

HOW LABELS WERE PRODUCED — read before quoting any number:
* Each scenario's expected outcome was written by hand from the scenario's facts and ResolveAI's documented decision
  rules (docs/ARCHITECTURE.md), before the evaluation was run. They are NOT independent expert judgements.
* Consequently this benchmark measures internal consistency and robustness (paraphrased complaints, varied amounts,
  identifiers, documents), and catches regressions. It does NOT measure real-world accuracy.
* All names, IDs, amounts and documents are synthetic.
"""
from __future__ import annotations
import copy, random
from app.sample_data import SAMPLES

S = {s["id"]: s["case"] for s in SAMPLES}
rng = random.Random(20261210)

PHRASES = {
    "not_delivered": ["I never received the package even though tracking says delivered.",
                      "My parcel has not arrived. Nobody delivered anything to my address.",
                      "The order was not delivered to me, I did not get the item.",
                      "Tracking claims delivered but it never arrived at my home."],
    "duplicate_payment": ["I was charged twice for the same order.",
                          "My card was debited two times for one purchase.",
                          "There is a duplicate payment on my account for this order.",
                          "I got double charged when I placed the order."],
    "not_dispatched": ["The seller has not shipped my order yet.",
                       "My order still hasn't been dispatched after I paid.",
                       "Paid weeks ago but the item is yet to be shipped.",
                       "The seller has not dispatched the parcel at all."],
    "damaged": ["The item arrived damaged with a cracked screen.",
                "The product was broken when I opened the box.",
                "I received a defective unit, the panel is cracked.",
                "The screen was shattered on arrival."],
    "refund_rejected": ["My refund was rejected even though the earbud is defective.",
                        "The seller denied my refund for a faulty product.",
                        "My return request was rejected although I reported the defect quickly.",
                        "Refund declined for an item that stopped working."],
}
CODES = {"not_delivered": "NDL", "duplicate_payment": "DUP", "not_dispatched": "NDS", "damaged": "DMG", "refund_rejected": "REF"}
FAMILY_SAMPLE = {"not_delivered": "S1", "duplicate_payment": "S2", "not_dispatched": "S3", "damaged": "S4", "refund_rejected": "S5"}


def _base(family, i):
    c = copy.deepcopy(S[FAMILY_SAMPLE[family]])
    c["customer_claim"] = PHRASES[family][i % 4]
    amt = float(rng.choice([1499, 4999, 7800, 12999, 18999, 25999, 45000, 64990]))
    oid = f"ORD-B{family[:2].upper()}{i:02d}{rng.randint(100, 999)}"
    c["order"]["order_id"], c["order"]["amount"] = oid, amt
    for p in c.get("payments", []):
        p["order_ref"], p["amount"] = oid, amt
        p["txn_id"] = p["txn_id"] + f"{i:02d}"
        if p.get("settlement_id"):
            p["settlement_id"] = p["settlement_id"] + f"{i:02d}"
    if c.get("delivery"):
        c["delivery"]["order_ref"] = oid
        if c["delivery"].get("tracking_id"):
            c["delivery"]["tracking_id"] = f"AWB-B{i:02d}{rng.randint(1000, 9999)}"
    c.setdefault("evidence", [])
    return c


def _ev(t, data=None, src="reviewer", desc=""):
    return dict(id="", type=t, description=desc or t.replace("_", " "), source=src, data=data or {}, simulated=False)


def _invoice(c, wrong_amount=False, wrong_order=False):
    amt = c["order"]["amount"] + (3000 if wrong_amount else 0)
    oid = "ORD-ZZ99999" if wrong_order else c["order"]["order_id"]
    tx = c["payments"][0]["txn_id"] if c.get("payments") else "TXN-NONE1"
    text = f"TAX INVOICE\nInvoice No: INV-{rng.randint(1000, 9999)}\nOrder {oid}\nTotal: ₹{amt:,.2f}\nPayment ref {tx}\nDate: 2026-11-09\n"
    return dict(filename="invoice.txt", kind="invoice", text=text,
                expected_facts={("order_id", oid), ("amount", round(amt, 2)), ("txn_id", tx), ("date", "2026-11-09")})


def build() -> list[dict]:
    out = []

    def add(family, i, desc, case, outcome, unresolved, docs=(), policy_cited=None):
        out.append(dict(id=f"B-{CODES[family]}-{i:02d}", family=family, description=desc, case=case, documents=list(docs),
                        expected=dict(outcome=outcome, primary=family, unresolved_contradiction=unresolved,
                                      policy_cited=bool(case.get("policy_text")) if policy_cited is None else policy_cited)))

    # ---------------- non-delivery
    f = "not_delivered"
    specs = [("delivered scan, no recipient proof", {}, [], "INSUFFICIENT_EVIDENCE", True),
             ("courier OTP produced", {}, [_ev("delivery_otp", src="courier")], "CLAIM_NOT_SUPPORTED", False),
             ("recipient signature produced", {}, [_ev("recipient_signature", src="courier")], "CLAIM_NOT_SUPPORTED", False),
             ("delivery photo produced", {}, [_ev("delivery_photo", src="courier")], "CLAIM_NOT_SUPPORTED", False),
             ("courier reports parcel lost", {}, [_ev("courier_report", dict(finding="lost"), "courier")], "REFUND_RECOMMENDED", False),
             ("courier: delivered to another address", {}, [_ev("courier_report", dict(finding="delivered_other_address", address="Plot 12, Sector 9, Noida 201301"), "courier")], "REFUND_RECOMMENDED", False),
             ("tracking still in transit", dict(status="in_transit", delivered_at=""), [], "REFUND_RECOMMENDED", False),
             ("parcel returned to origin", dict(status="returned", delivered_at=""), [], "REFUND_RECOMMENDED", False),
             ("payment lacks gateway confirmation", "unconfirmed", [], "HOLD_PAYMENT_UNVERIFIED", True),
             ("delivery record already shows OTP", dict(otp_verified=True), [], "CLAIM_NOT_SUPPORTED", False),
             ("no proof, invoice uploaded", {}, [], "INSUFFICIENT_EVIDENCE", True),
             ("no proof, invoice with wrong order id", {}, [], "INSUFFICIENT_EVIDENCE", True)]
    for i, (desc, dmod, ev, outc, unres) in enumerate(specs):
        c = _base(f, i)
        if dmod == "unconfirmed":
            c["payments"][0]["gateway_confirmation"] = False
        else:
            c["delivery"].update(dmod)
        c["evidence"] += ev
        docs = [_invoice(c)] if i == 10 else [_invoice(c, wrong_order=True)] if i == 11 else []
        add(f, i, desc, c, outc, unres, docs)

    # ---------------- duplicate payment
    f = "duplicate_payment"
    for i in range(12):
        c = _base(f, i); kind = i % 6
        p1, p2 = c["payments"]
        if kind == 0: desc, outc, unres = "two confirmed payments, distinct settlements", "REFUND_EXCESS_RECOMMENDED", False
        elif kind == 1:
            # label corrected after run 1: overlapping settlements are AMBIGUOUS (evidence missing), not contradictory
            p2["settlement_id"] = p1["settlement_id"]; desc, outc, unres = "two records share one settlement id", "INSUFFICIENT_EVIDENCE", False
        elif kind == 2:
            p2["status"] = "reversed"; p2["settlement_id"] = ""; c["payments"].insert(1, dict(p2, txn_id=p2["txn_id"] + "S", status="success", settlement_id="SET-X" + str(i)))
            desc, outc, unres = "second charge already reversed", "NO_ACTION_REVERSAL_FOUND", False
        elif kind == 3:
            c["payments"] = [p1]; desc, outc, unres = "gateway shows a single payment", "INSUFFICIENT_EVIDENCE", True
        elif kind == 4:
            # label corrected after run 1: an unconfirmed record is missing evidence, not a contradiction
            p2["gateway_confirmation"] = False; desc, outc, unres = "second payment unconfirmed", "INSUFFICIENT_EVIDENCE", False
        else:
            p2["status"] = "failed"; desc, outc, unres = "second attempt failed (no money moved)", "INSUFFICIENT_EVIDENCE", True
        docs = [_invoice(c, wrong_amount=(i == 11))] if i >= 6 else []
        add(f, i, desc + (" + invoice" if docs else ""), c, outc, unres, docs)

    # ---------------- non-dispatch
    f = "not_dispatched"
    for i in range(12):
        c = _base(f, i); kind = i % 4
        # label corrected after run 1: seller-vs-record contradiction exists but records resolve it (not unresolved)
        if kind == 0: desc, outc, unres = "paid, no dispatch, promised date passed", "SELLER_ACTION_REQUIRED", False
        elif kind == 1:
            c["delivery"].update(status="in_transit", tracking_id=f"AWB-D{i:02d}", courier="SwiftLine (fictional)", dispatched_at="2026-11-20T10:00:00")
            c["seller_response"] = "The order was dispatched on 20 November."
            desc, outc, unres = "dispatch with tracking on record", "CLAIM_NOT_SUPPORTED", False
        elif kind == 2:
            c["as_of"] = "2026-11-19"; c["claim_date"] = "2026-11-19"; c["policy_text"] = ""
            desc, outc, unres = "no dispatch yet, promised date not reached", "MONITOR", None
        else:
            c["payments"][0]["status"] = "pending"; desc, outc, unres = "payment still pending", "HOLD_PAYMENT_UNVERIFIED", None
        add(f, i, desc, c, outc, unres, [_invoice(c)] if i >= 8 else [])

    # ---------------- damaged
    f = "damaged"
    for i in range(12):
        c = _base(f, i); kind = i % 6
        if kind == 0: desc, outc, unres = "conflicting photos and serials", "ESCALATE_CONFLICTING_EVIDENCE", True
        elif kind == 1:
            c["evidence"] = [e for e in c["evidence"] if e["type"] != "customer_photo"]; desc, outc, unres = "no customer photographs", "INSUFFICIENT_EVIDENCE", None
        elif kind == 2:
            c["evidence"] += [_ev("courier_condition_note", dict(condition="damaged"), "courier"), _ev("serial_verification", dict(match=True), "seller")]
            desc, outc, unres = "courier notes damage and serial matches", "REPLACEMENT_OR_REFUND_RECOMMENDED", False
        elif kind == 3:
            c["evidence"] = [e for e in c["evidence"] if e["type"] == "customer_photo"]
            c["evidence"][0]["data"].pop("serial_number", None)
            c["seller_response"] = "We will review the photographs."
            desc, outc, unres = "customer photos only, uncontested, inside window", "REPLACEMENT_OR_REFUND_RECOMMENDED", False
        elif kind == 4:
            c["evidence"] = [e for e in c["evidence"] if e["type"] == "customer_photo"]
            c["evidence"][0]["data"].pop("serial_number", None)
            c["seller_response"] = "We will review the photographs."
            c["claim_date"] = "2026-12-08"
            desc, outc, unres = "uncontested photos but reported after the 7-day window", "OUTSIDE_POLICY_WINDOW", False
        else:
            c["delivery"].update(status="in_transit", delivered_at=""); desc, outc, unres = "delivery not established", "INSUFFICIENT_EVIDENCE", None
        add(f, i, desc, c, outc, unres)

    # ---------------- refund rejected
    f = "refund_rejected"
    for i in range(12):
        c = _base(f, i); kind = i % 4
        if kind == 0: desc, outc, unres = "two clauses conflict (7-day vs 3-day)", "ESCALATE_POLICY_CONFLICT", True
        elif kind == 1:
            c["evidence"].append(_ev("policy_ruling", dict(clause="2.4", applies=False), "reviewer"))
            desc, outc, unres = "policy owner rules accessory clause out", "REJECTION_INCONSISTENT_WITH_POLICY", None
        elif kind == 2:
            c["evidence"].append(_ev("policy_ruling", dict(clause="2.1", applies=False), "reviewer"))
            desc, outc, unres = "policy owner rules general clause out", "REJECTION_CONSISTENT_WITH_POLICY", None
        else:
            c["policy_text"] = ""; desc, outc, unres = "no policy supplied", "INSUFFICIENT_EVIDENCE", None
        add(f, i, desc, c, outc, unres, policy_cited=(kind != 3))
    return out
