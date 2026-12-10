"""Agent 1 - Payment Verification. Pure rule-based, deterministic."""
from __future__ import annotations
from ..util import inr
from .base import finding, result

OK = {"success", "captured", "settled", "paid", "completed"}
PENDING = {"pending", "initiated", "processing", "authorized"}
FAILED = {"failed", "declined", "cancelled", "canceled"}
REVERSED = {"reversed", "refunded", "reversal"}


def run(case, ctx):
    order, pays = case["order"], case.get("payments", [])
    oid, amt = order["order_id"], float(order.get("amount") or 0)
    F, checks, missing = [], [], []
    facts = dict(count=len(pays), successful=0, verified_total=0.0, unconfirmed=0, pending=0, failed=0, reversed_total=0.0,
                 net_paid=0.0, duplicate_candidate=False, duplicate_excess=0.0, same_settlement=False, already_reversed=False,
                 verified_paid=False, amount_mismatch=False, order_amount=amt)
    if not pays:
        F.append(finding("PAY-0", "missing", "No payment record submitted", "No gateway transaction was provided, so payment cannot be verified.", "high"))
        missing.append(("gateway_confirmation", "No transaction record exists for this order."))
        return result("payment", "Payment Verification Agent", "No payment records available.", F, [("Payment record present", "fail", "none submitted")],
                      missing, "inconclusive", "Payment cannot be verified.", facts)

    succ = []
    seen_txn = {}
    for p in pays:
        st = str(p.get("status", "")).lower()
        ref = f"PAY:{p['txn_id']}"
        sim = bool(p.get("simulated"))
        seen_txn[p["txn_id"]] = seen_txn.get(p["txn_id"], 0) + 1
        if p.get("order_ref") and p["order_ref"] != oid:
            F.append(finding(f"PAY-REF-{p['txn_id']}", "concern", "Transaction references a different order",
                             f"{p['txn_id']} references '{p['order_ref']}' but the dispute is for '{oid}'.", "high", [ref], sim))
        if st in OK:
            facts["successful"] += 1
            succ.append(p)
            if p.get("gateway_confirmation"):
                facts["verified_total"] += float(p["amount"])
            else:
                facts["unconfirmed"] += 1
                F.append(finding(f"PAY-GW-{p['txn_id']}", "missing", "Gateway confirmation missing",
                                 f"{p['txn_id']} ({inr(p['amount'])}) is marked successful but has no gateway confirmation.", "high", [ref], sim))
                missing.append(("gateway_confirmation", f"Transaction {p['txn_id']} is unconfirmed."))
        elif st in PENDING:
            facts["pending"] += 1
            F.append(finding(f"PAY-PEND-{p['txn_id']}", "concern", "Transaction still pending",
                             f"{p['txn_id']} is '{st}'. Pending transactions may auto-fail or later settle.", "medium", [ref], sim))
        elif st in FAILED:
            facts["failed"] += 1
            F.append(finding(f"PAY-FAIL-{p['txn_id']}", "info", "Failed transaction on record",
                             f"{p['txn_id']} failed; no money should have moved unless the customer reports a debit.", "low", [ref], sim))
        elif st in REVERSED:
            facts["reversed_total"] += float(p["amount"])
            F.append(finding(f"PAY-REV-{p['txn_id']}", "verified", "Reversal recorded",
                             f"{p['txn_id']} reverses {inr(p['amount'])}.", "low", [ref], sim))
        else:
            F.append(finding(f"PAY-UNK-{p['txn_id']}", "concern", "Unrecognised transaction status", f"Status '{st}' is not recognised.", "medium", [ref], sim))
    for t, n in seen_txn.items():
        if n > 1:
            F.append(finding(f"PAY-DUPID-{t}", "concern", "Repeated transaction reference", f"Reference {t} appears {n} times; this may be a duplicated record rather than two charges.", "medium", [f"PAY:{t}"]))
    settles = [p["settlement_id"] for p in succ if p.get("settlement_id")]
    dup_settle = len(settles) != len(set(settles))
    gross = sum(float(p["amount"]) for p in succ)
    facts["net_paid"] = gross - facts["reversed_total"]
    facts["same_settlement"] = dup_settle
    if len(succ) >= 2:
        if dup_settle:
            F.append(finding("PAY-SETTLE", "concern", "Successful records share a settlement ID",
                             "Two successful records resolve to the same settlement, which suggests one charge recorded twice. A settlement report is needed to tell.", "high",
                             [f"PAY:{p['txn_id']}" for p in succ], any(p.get("simulated") for p in pays)))
            missing.append(("settlement_report", "Settlement IDs overlap between successful records."))
        elif facts["net_paid"] > amt + 0.01:
            facts["duplicate_candidate"] = True
            facts["duplicate_excess"] = round(facts["net_paid"] - amt, 2)
            F.append(finding("PAY-DUP", "concern", "Multiple successful payments for one order",
                             f"{len(succ)} successful payments with distinct settlements total {inr(gross)} against an order value of {inr(amt)}; excess {inr(facts['duplicate_excess'])}.",
                             "high", [f"PAY:{p['txn_id']}" for p in succ], any(p.get("simulated") for p in pays)))
        elif facts["reversed_total"] > 0:
            facts["already_reversed"] = True
            F.append(finding("PAY-DUP-REV", "verified", "Duplicate charge already reversed",
                             f"Net amount paid after reversals is {inr(facts['net_paid'])}, equal to the order value.", "low",
                             [f"PAY:{p['txn_id']}" for p in pays], any(p.get("simulated") for p in pays)))
    if len(succ) == 1 and abs(float(succ[0]["amount"]) - amt) > 0.01 and amt:
        facts["amount_mismatch"] = True
        F.append(finding("PAY-AMT", "concern", "Amount differs from order value",
                         f"Payment {inr(succ[0]['amount'])} vs order {inr(amt)}.", "medium", [f"PAY:{succ[0]['txn_id']}"]))
    facts["verified_paid"] = facts["verified_total"] > 0
    if facts["verified_paid"] and not any(f["kind"] == "concern" and f["severity"] == "high" for f in F):
        F.insert(0, finding("PAY-OK", "verified", "Payment verified by gateway",
                            f"{inr(facts['verified_total'])} confirmed by the gateway for order {oid}.", "low", [f"PAY:{p['txn_id']}" for p in succ]))
    checks += [("Payment record present", "pass", f"{len(pays)} record(s)"),
               ("Gateway-confirmed success", "pass" if facts["verified_paid"] else "fail", inr(facts["verified_total"])),
               ("Duplicate charge detected", "flag" if facts["duplicate_candidate"] else "pass", inr(facts["duplicate_excess"]) if facts["duplicate_candidate"] else "none"),
               ("Settlement IDs distinct", "flag" if dup_settle else "pass", "overlap" if dup_settle else "distinct or n/a")]

    claim_types = {c["type"] for c in ctx["claims"]}
    if "duplicate_payment" in claim_types:
        if facts["duplicate_candidate"] and facts["unconfirmed"] == 0:
            stance, why = "favours_customer", "Gateway shows more than one confirmed, separately settled payment."
        elif facts["already_reversed"]:
            stance, why = "neutral", "Duplicate existed but has already been reversed."
        elif facts["same_settlement"] or facts["unconfirmed"]:
            stance, why = "inconclusive", "Records overlap or lack confirmation; a second charge is not established."
        else:
            stance, why = "favours_seller", "Gateway shows one successful payment only."
    else:
        stance, why = ("neutral", "Payment is verified and not itself in dispute.") if facts["verified_paid"] else ("inconclusive", "Payment is not verified.")
    summary = (f"{facts['successful']} successful, {facts['pending']} pending, {facts['failed']} failed, "
               f"net verified {inr(facts['net_paid'])} vs order {inr(amt)}.")
    return result("payment", "Payment Verification Agent", summary, F, checks, missing, stance, why, facts)
