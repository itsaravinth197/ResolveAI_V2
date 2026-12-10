"""Agent 2 - Fulfilment Verification. Pure rule-based, deterministic."""
from __future__ import annotations
import re
from ..util import parse_dt, tokens, days_between
from .base import finding, result, of_type

DELIVERED_WORDS = ("delivered",)


def _norm_status(s: str) -> str:
    s = (s or "").lower().replace("-", "_").replace(" ", "_")
    return s or "unknown"


def address_mismatch(a: str, b: str):
    if not a or not b:
        return None
    pa, pb = re.findall(r"\b\d{6}\b", a), re.findall(r"\b\d{6}\b", b)
    if pa and pb:
        return pa[-1] != pb[-1]
    ta, tb = tokens(a), tokens(b)
    return (len(ta & tb) / max(1, len(ta | tb))) < 0.4


def run(case, ctx):
    order, d, pool = case["order"], case.get("delivery"), ctx["pool"]
    F, checks, missing = [], [], []
    claim_types = {c["type"] for c in ctx["claims"]}
    seller_types = {c["type"] for c in ctx["seller_claims"]}
    facts = dict(status="unknown", delivered=False, dispatched=False, proofs=[], proof_present=False, address_mismatch=None,
                 courier_finding=None, overdue_dispatch=None, anomalies=0, days_since_payment=None, record_present=bool(d),
                 dispatch_proof=False, simulated_proof=False)
    otp = of_type(pool, "delivery_otp"); sig = of_type(pool, "recipient_signature"); photo = of_type(pool, "delivery_photo")
    creport = of_type(pool, "courier_report"); dproof = of_type(pool, "seller_dispatch_proof")
    if not d and not (creport or dproof):
        F.append(finding("DEL-0", "missing", "No delivery record submitted", "No tracking or courier data was provided.", "high"))
        missing.append(("courier_report", "No delivery information is on file."))
        return result("fulfilment", "Fulfilment Verification Agent", "No delivery record available.", F, [("Delivery record present", "fail", "none")],
                      missing, "inconclusive", "Delivery cannot be examined.", facts)
    d = d or {}
    status = _norm_status(d.get("status"))
    facts["status"] = status
    delivered_rec = status == "delivered"
    facts["delivered"] = delivered_rec
    scans = sorted([s for s in d.get("scans", []) if s.get("ts")], key=lambda s: parse_dt(s["ts"]) or parse_dt("1970-01-01"))
    sstat = [(s.get("status") or "").lower() for s in scans]
    ref = f"DEL:{d.get('tracking_id') or 'record'}"
    if d.get("order_ref") and d["order_ref"] != order["order_id"]:
        F.append(finding("DEL-REF", "concern", "Delivery record references a different order",
                         f"Tracking record cites '{d['order_ref']}' but the dispute is for '{order['order_id']}'.", "high", [ref]))
        facts["anomalies"] += 1

    # --- dispatch ---
    disp_at = d.get("dispatched_at") or next((dp["data"].get("dispatched_at") for dp in dproof if dp.get("data", {}).get("dispatched_at")), "")
    facts["dispatch_proof"] = bool(dproof)
    facts["dispatched"] = bool(disp_at) or status in ("in_transit", "out_for_delivery", "delivered", "dispatched", "returned") or \
        any(k in x for x in sstat for k in ("dispatch", "shipped", "picked")) or bool(dproof)
    ref_date = ctx["as_of"]
    pay_ts = [p.get("timestamp") for p in case.get("payments", []) if str(p.get("status", "")).lower() in ("success", "captured", "settled", "paid") and p.get("timestamp")]
    if pay_ts:
        facts["days_since_payment"] = round(days_between(min(pay_ts), ref_date.isoformat()) or 0, 1)
    promised = order.get("promised_dispatch_by")
    if not facts["dispatched"]:
        if promised and parse_dt(promised):
            facts["overdue_dispatch"] = ref_date > parse_dt(promised)
        F.append(finding("DEL-NODISP", "concern", "No dispatch recorded",
                         f"No dispatch date, scan or manifest exists. Days since payment: {facts['days_since_payment']}." +
                         (f" Promised dispatch by {promised}." if promised else " No promised dispatch date was recorded."),
                         "high" if facts["overdue_dispatch"] else "medium", [ref]))
        if "dispatched" in seller_types:
            missing.append(("seller_dispatch_proof", "The seller states the order was dispatched but no manifest or AWB exists."))
    elif dproof:
        F.append(finding("DEL-DPROOF", "verified", "Dispatch supported by seller proof", "A dispatch manifest/AWB is on file.", "low",
                         [f"EV:{e['id']}" for e in dproof]))

    # --- proof ---
    proofs = []
    if d.get("otp_verified") is True or otp: proofs.append("OTP")
    if d.get("signature") is True or sig: proofs.append("signature")
    if d.get("photo") is True or photo: proofs.append("photo")
    facts["proofs"] = proofs
    facts["proof_present"] = bool(proofs)
    facts["simulated_proof"] = any(e.get("simulated") for e in otp + sig + photo)
    proof_refs = [f"EV:{e['id']}" for e in otp + sig + photo]

    # --- courier report / address ---
    for cr in creport:
        facts["courier_finding"] = (cr.get("data") or {}).get("finding")
    deliv_addr = d.get("delivered_address") or next((cr["data"].get("address") for cr in creport if cr.get("data", {}).get("address")), "")
    mism = address_mismatch(deliv_addr, order.get("shipping_address"))
    if facts["courier_finding"] in ("delivered_other_address", "delivered_to_other_address"):
        mism = True
    facts["address_mismatch"] = mism
    sim_cr = any(e.get("simulated") for e in creport)
    if facts["courier_finding"] in ("lost", "not_delivered"):
        F.append(finding("DEL-CRLOST", "concern", "Courier confirms parcel was not delivered",
                         f"Courier investigation reports '{facts['courier_finding']}', which contradicts the delivered scan.", "high",
                         [f"EV:{e['id']}" for e in creport], sim_cr))
        facts["anomalies"] += 1
    if mism:
        F.append(finding("DEL-ADDR", "concern", "Delivery address does not match shipping address",
                         f"Delivered to '{deliv_addr or 'a different address (per courier)'}' but the order ships to '{order.get('shipping_address')}'.", "high",
                         [ref] + [f"EV:{e['id']}" for e in creport], sim_cr))
        facts["anomalies"] += 1
    elif mism is False:
        F.append(finding("DEL-ADDR-OK", "verified", "Delivery address matches", "Recorded delivery address is consistent with the shipping address.", "low", [ref]))

    # --- timeline ---
    da, dd = parse_dt(d.get("dispatched_at")), parse_dt(d.get("delivered_at"))
    if da and dd and dd < da:
        F.append(finding("DEL-ORDER", "concern", "Delivered before dispatch", "Delivery timestamp precedes dispatch timestamp.", "high", [ref])); facts["anomalies"] += 1
    od = parse_dt(order.get("order_date"))
    if od and da and da < od:
        F.append(finding("DEL-PREORD", "concern", "Dispatched before order was placed", "Dispatch timestamp precedes order date.", "medium", [ref])); facts["anomalies"] += 1
    if delivered_rec and scans and not any("out for delivery" in x or "out_for_delivery" in x for x in sstat):
        F.append(finding("DEL-NOOFD", "concern", "No 'out for delivery' scan before delivery",
                         "Scan history jumps to delivered without an out-for-delivery event.", "medium", [ref])); facts["anomalies"] += 1
    if dd and (dd.hour >= 23 or dd.hour < 5):
        F.append(finding("DEL-HOUR", "concern", "Delivery recorded at an unusual hour",
                         f"Delivered at {dd.strftime('%H:%M')}; residential deliveries at this hour are uncommon (heuristic, not conclusive).", "low", [ref])); facts["anomalies"] += 1

    # --- delivered: proof ---
    if delivered_rec or facts["courier_finding"] in ("delivered_to_customer", "delivered_other_address"):
        if facts["proof_present"]:
            F.append(finding("DEL-PROOF", "verified", "Recipient-level delivery proof present",
                             "Proof on file: " + ", ".join(proofs) + ".", "low", [ref] + proof_refs, facts["simulated_proof"]))
        else:
            F.append(finding("DEL-NOPROOF", "concern", "Marked delivered but no recipient-level proof",
                             "The courier scan says delivered, but there is no OTP, signature or delivery photograph. A scan alone cannot show who received the parcel.",
                             "high", [ref]))
            if "not_delivered" in claim_types or "delivered" in seller_types:
                for code, why in (("delivery_otp", "Delivered scan without OTP."), ("recipient_signature", "No signature recorded."),
                                  ("delivery_photo", "No hand-over photograph."), ("courier_report", "Delivery is disputed and unsupported by proof.")):
                    if code == "courier_report" and creport:
                        continue
                    missing.append((code, why))
    elif status in ("in_transit", "out_for_delivery", "dispatched"):
        F.append(finding("DEL-TRANSIT", "info", "Parcel not yet delivered", f"Latest status is '{status}'.", "medium", [ref]))
    elif status in ("returned", "lost"):
        F.append(finding("DEL-RTO", "concern", f"Parcel marked {status}", "The courier reports the parcel did not reach the customer.", "high", [ref]))
    checks += [("Delivery record present", "pass", status),
               ("Dispatch evidenced", "pass" if facts["dispatched"] else "fail", disp_at or "no dispatch data"),
               ("Recipient-level proof", "pass" if facts["proof_present"] else ("fail" if delivered_rec else "n/a"), ", ".join(proofs) or "none"),
               ("Address consistent", "n/a" if mism is None else ("fail" if mism else "pass"), deliv_addr or "not recorded"),
               ("Timeline anomalies", "flag" if facts["anomalies"] else "pass", str(facts["anomalies"]))]
    # --- stance ---
    if "not_dispatched" in claim_types:
        if not facts["dispatched"]:
            stance, why = "favours_customer", "No dispatch exists on any record."
        else:
            stance, why = "favours_seller", "A dispatch is recorded."
    elif "not_delivered" in claim_types:
        if facts["courier_finding"] in ("lost", "not_delivered") or mism or status in ("returned", "lost"):
            stance, why = "favours_customer", "Courier evidence shows the parcel did not reach the customer's address."
        elif delivered_rec and facts["proof_present"]:
            stance, why = "favours_seller", "Delivery is backed by " + ", ".join(proofs) + "."
        elif delivered_rec:
            stance, why = "inconclusive", "Delivered scan exists but nothing proves who received the parcel."
        else:
            stance, why = "favours_customer", f"Parcel status is '{status}', not delivered."
    else:
        stance, why = ("neutral", "Delivery is established and not itself in dispute.") if delivered_rec else ("inconclusive", f"Status is '{status}'.")
    summary = f"Status '{status}'; dispatch {'evidenced' if facts['dispatched'] else 'not evidenced'}; proof: {', '.join(proofs) or 'none'}; anomalies: {facts['anomalies']}."
    return result("fulfilment", "Fulfilment Verification Agent", summary, F, checks, missing, stance, why, facts)
