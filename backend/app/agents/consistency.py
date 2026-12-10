"""Agent 4 - Evidence Consistency. Detects contradictions and builds the claim<->evidence relationship map."""
from __future__ import annotations
from ..util import parse_dt, inr
from .base import finding, result, of_type

CUST_TEXT = {"not_delivered": "Customer says the order was never received", "duplicate_payment": "Customer says they were charged more than once",
             "not_dispatched": "Customer says the seller has not dispatched the order", "damaged": "Customer says the item is damaged or defective",
             "refund_rejected": "Customer says a valid refund was wrongly rejected", "unclassified": "Customer complaint (type not recognised)"}
SELL_TEXT = {"delivered": "Seller says the order was delivered", "dispatched": "Seller says the order was dispatched",
             "no_damage": "Seller says the item left in good condition", "rejected": "Seller rejected the refund / return request",
             "already_refunded": "Seller says the excess was already refunded or reversed", "payment_single": "Seller says only one payment was received"}


def run(case, ctx):
    order, pool = case["order"], ctx["pool"]
    pf, ff, pl = ctx["facts"].get("payment", {}), ctx["facts"].get("fulfilment", {}), ctx["facts"].get("policy", {})
    ct = [c["type"] for c in ctx["claims"]]
    st = {c["type"] for c in ctx["seller_claims"]}
    d = case.get("delivery") or {}
    dref = f"DEL:{d.get('tracking_id') or 'record'}"
    pref = [f"PAY:{p['txn_id']}" for p in case.get("payments", [])]
    F, missing, contras, links, claims = [], [], [], [], []
    cid = {t: f"CLAIM:C{i+1}" for i, t in enumerate(ct)}
    sid = {t: f"CLAIM:S{i+1}" for i, t in enumerate(sorted(st))}
    cstat = {t: ("unverified", "No evidence either supports or contradicts this yet.") for t in ct}
    sstat = {t: ("unverified", "No supporting evidence submitted.") for t in st}

    def contra(key, typ, title, desc, a, b, res, note, sev, refs, sim=False):
        contras.append(dict(id=f"X-{key}", type=typ, title=title, description=desc, between=[a, b], resolution=res, resolution_note=note,
                            severity=sev, refs=refs, simulated=sim))

    sim_proof = ff.get("simulated_proof")
    sim_cr = any(e.get("simulated") for e in of_type(pool, "courier_report"))
    # ---------------- not delivered ----------------
    if "not_delivered" in ct or "delivered" in st:
        deliv = ff.get("delivered")
        if "not_delivered" in ct and deliv:
            a, b = ("Customer", "Order was not received"), ("Courier record", f"Status 'delivered'{' at ' + d['delivered_at'] if d.get('delivered_at') else ''}")
            if ff.get("address_mismatch") or ff.get("courier_finding") in ("lost", "not_delivered"):
                contra("DELIV", "claim_vs_record", "Delivered scan contradicted by courier evidence", "The record says delivered but courier evidence shows the parcel did not reach the customer's address.",
                       a, b, "favours_customer", "Courier evidence undermines the delivered scan.", "high", [cid["not_delivered"], dref], sim_cr)
                cstat["not_delivered"] = ("supported", "Courier evidence is inconsistent with delivery to the customer.")
                links.append(dict(**{"from": cid["not_delivered"], "to": dref, "relation": "supports", "note": "Delivery address mismatch / courier finding"}))
            elif ff.get("proof_present"):
                contra("DELIV", "claim_vs_record", "Customer denies receipt, recipient proof exists", "The customer's denial conflicts with a delivered record backed by " + ", ".join(ff["proofs"]) + ".",
                       a, b, "favours_seller", "Recipient-level proof supports delivery; the customer should be asked to explain.", "medium", [cid["not_delivered"], dref], sim_proof)
                cstat["not_delivered"] = ("contradicted", "Delivery is backed by " + ", ".join(ff["proofs"]) + ".")
                links.append({"from": cid["not_delivered"], "to": dref, "relation": "contradicts", "note": "Delivered with recipient proof"})
            else:
                contra("DELIV", "claim_vs_record", "Customer denies receipt, courier says delivered, no recipient proof",
                       "The statements cannot be reconciled: the delivered scan has no OTP, signature or photograph to show who received the parcel.",
                       a, b, "unresolved", "Neither side is established; recipient-level proof or a courier investigation is needed.", "high", [cid["not_delivered"], dref])
                cstat["not_delivered"] = ("contested", "Courier says delivered but offers no recipient-level proof.")
                links.append({"from": cid["not_delivered"], "to": dref, "relation": "contradicts", "note": "Delivered scan (unproven)"})
        elif "not_delivered" in ct:
            cstat["not_delivered"] = ("supported", f"Delivery record status is '{ff.get('status')}', not delivered.")
            links.append({"from": cid["not_delivered"], "to": dref, "relation": "supports", "note": f"Status {ff.get('status')}"})
        if "delivered" in st:
            if deliv and ff.get("proof_present") and not ff.get("address_mismatch"):
                sstat["delivered"] = ("supported", "Delivered with " + ", ".join(ff["proofs"]) + ".")
                links.append({"from": sid["delivered"], "to": dref, "relation": "supports", "note": "Recipient proof"})
            elif deliv:
                sstat["delivered"] = ("unverified", "Delivered scan exists but recipient-level proof is missing.")
                links.append({"from": sid["delivered"], "to": dref, "relation": "unverified", "note": "Scan only, no proof"})
            else:
                contra("SELLDEL", "claim_vs_record", "Seller says delivered, record does not", "Seller states delivery, but the tracking status is '" + str(ff.get("status")) + "'.",
                       ("Seller", "Order was delivered"), ("Courier record", f"Status '{ff.get('status')}'"), "favours_customer", "Seller statement is not reflected in the tracking record.", "high", [sid["delivered"], dref])
                sstat["delivered"] = ("contradicted", "Tracking record does not show delivery.")
                links.append({"from": sid["delivered"], "to": dref, "relation": "contradicts", "note": f"Status {ff.get('status')}"})
    # ---------------- not dispatched ----------------
    if "not_dispatched" in ct:
        if not ff.get("dispatched"):
            cstat["not_dispatched"] = ("supported", "No dispatch date, scan or manifest exists on any record.")
            links.append({"from": cid["not_dispatched"], "to": dref, "relation": "supports", "note": "No dispatch recorded"})
            if "dispatched" in st:
                contra("DISP", "claim_vs_record", "Seller says dispatched, no dispatch record exists", "The seller's statement has no manifest, AWB or scan behind it.",
                       ("Seller", "Order was dispatched"), ("Tracking record", "No dispatch event"), "favours_customer", "Dispatch is only a statement until proof is supplied.", "high", [sid["dispatched"], dref])
                sstat["dispatched"] = ("contradicted", "No dispatch evidence exists.")
                links.append({"from": sid["dispatched"], "to": dref, "relation": "contradicts", "note": "No dispatch event"})
        else:
            cstat["not_dispatched"] = ("contradicted", "A dispatch is on record.")
            links.append({"from": cid["not_dispatched"], "to": dref, "relation": "contradicts", "note": "Dispatch recorded"})
    elif "dispatched" in st:
        sstat["dispatched"] = ("supported", "Dispatch recorded.") if ff.get("dispatched") else ("unverified", "No dispatch evidence.")
    # ---------------- duplicate payment ----------------
    if "duplicate_payment" in ct:
        if pf.get("duplicate_candidate") and not pf.get("unconfirmed"):
            cstat["duplicate_payment"] = ("supported", f"Gateway confirms excess of {inr(pf['duplicate_excess'])}.")
            for r in pref: links.append({"from": cid["duplicate_payment"], "to": r, "relation": "supports", "note": "Confirmed successful payment"})
        elif pf.get("already_reversed"):
            cstat["duplicate_payment"] = ("supported", "Duplicate existed and was reversed.")
        elif pf.get("same_settlement") or pf.get("unconfirmed"):
            cstat["duplicate_payment"] = ("unverified", "Records overlap or are unconfirmed.")
            for r in pref: links.append({"from": cid["duplicate_payment"], "to": r, "relation": "unverified", "note": "Needs settlement/confirmation"})
        else:
            contra("DUP", "claim_vs_record", "Customer reports two charges, gateway shows one", "Only one successful payment exists in gateway records.",
                   ("Customer", "Charged more than once"), ("Gateway", "Single successful transaction"), "unresolved", "The customer's statement may show a different debit; it must be compared.", "medium", [cid["duplicate_payment"]] + pref)
            cstat["duplicate_payment"] = ("contested", "Gateway shows a single successful payment.")
            for r in pref: links.append({"from": cid["duplicate_payment"], "to": r, "relation": "contradicts", "note": "Single payment"})
            missing.append(("bank_statement", "Gateway lists one successful payment; the customer's debit record is needed."))
    if "payment_single" in st:
        sstat["payment_single"] = ("supported", "Gateway shows one payment.") if not pf.get("duplicate_candidate") else ("contradicted", "Gateway shows multiple successful payments.")
        if pf.get("duplicate_candidate"):
            contra("SPAY", "claim_vs_record", "Seller says one payment, gateway shows several", "Gateway records contradict the seller.", ("Seller", "One payment"), ("Gateway", f"{pf['successful']} successful payments"),
                   "favours_customer", "Gateway-confirmed records outweigh the statement.", "high", [sid["payment_single"]] + pref)
            for r in pref: links.append({"from": sid["payment_single"], "to": r, "relation": "contradicts", "note": "Multiple payments"})
    if "already_refunded" in st:
        if pf.get("already_reversed"):
            sstat["already_refunded"] = ("supported", "Reversal recorded in gateway data.")
        else:
            sstat["already_refunded"] = ("unverified", "No reversal appears in the submitted payment records.")
            contra("REFD", "claim_vs_record", "Seller says reversed, no reversal on record", "No reversal transaction was submitted.", ("Seller", "Already refunded/reversed"), ("Gateway", "No reversal record"), "unresolved",
                   "A reversal reference is needed.", "medium", [sid["already_refunded"]] + pref)
    # ---------------- damaged ----------------
    cphotos, sphotos = of_type(pool, "customer_photo"), of_type(pool, "seller_pre_dispatch_photo")
    cond_notes, videos = of_type(pool, "courier_condition_note"), of_type(pool, "unboxing_video")
    damage_independent = None
    if "damaged" in ct:
        if not cphotos:
            missing.append(("customer_photo", "A condition claim without photographs cannot be assessed."))
        for n in cond_notes:
            damage_independent = (n.get("data", {}).get("condition") == "damaged", n)
        for v in videos:
            damage_independent = (bool(v.get("data", {}).get("shows_damage")), v)
        if "no_damage" in st:
            res, note, sev, sim = "unresolved", "Both sides describe the item's condition differently and no independent record exists.", "high", False
            if damage_independent:
                res = "favours_customer" if damage_independent[0] else "favours_seller"
                note, sev, sim = "Independent evidence (" + damage_independent[1]["type"].replace("_", " ") + ") addresses condition.", "medium", bool(damage_independent[1].get("simulated"))
            contra("COND", "claim_vs_claim", "Customer reports damage, seller says item shipped in good condition", "The two accounts of the item's condition are incompatible.",
                   ("Customer", "Item is damaged/defective"), ("Seller", "Item left in good condition"), res, note, sev, [cid["damaged"], sid["no_damage"]] + [f"EV:{e['id']}" for e in cphotos + sphotos], sim)
            for e in cphotos: links.append({"from": cid["damaged"], "to": f"EV:{e['id']}", "relation": "supports", "note": e.get("description", "customer photo")})
            for e in sphotos: links.append({"from": sid["no_damage"], "to": f"EV:{e['id']}", "relation": "supports", "note": e.get("description", "seller photo")})
            if not damage_independent:
                for code in ("courier_condition_note", "unboxing_video"):
                    missing.append((code, "Condition is disputed with no independent record."))
                if not sphotos:
                    missing.append(("seller_pre_dispatch_photo", "Seller asserts good condition without pre-dispatch photographs."))
        cstat["damaged"] = ("supported", "Independent evidence confirms damage.") if damage_independent and damage_independent[0] else \
            ("contested", "Photographs submitted by both sides disagree.") if cphotos and sphotos else \
            ("unverified", "Customer photographs submitted; not independently verified.") if cphotos else ("unverified", "No photographs submitted.")
        if cphotos and not (cphotos and sphotos):
            for e in cphotos: links.append({"from": cid["damaged"], "to": f"EV:{e['id']}", "relation": "supports", "note": e.get("description", "customer photo")})
        # serial number identity
        c_serials = {str(e["data"].get("serial_number")).strip().upper() for e in cphotos if e.get("data", {}).get("serial_number")}
        s_serials = {str(e["data"].get("serial_number")).strip().upper() for e in sphotos if e.get("data", {}).get("serial_number")}
        if order.get("serial_number"):
            s_serials.add(order["serial_number"].strip().upper())
        sv = of_type(pool, "serial_verification")
        if sv:
            ok_ = bool(sv[-1].get("data", {}).get("match"))
            F.append(finding("CON-SERIALV", "verified" if ok_ else "concern", "Serial verification " + ("confirms the unit" if ok_ else "shows a different unit"),
                             "A serial check " + ("matched the photographed unit to the unit sold." if ok_ else "found that the photographed unit is not the unit sold; the damage claim concerns a different device."), "medium", [f"EV:{sv[-1]['id']}"], bool(sv[-1].get("simulated"))))
            if not ok_:
                contra("SERIALV", "identifier_mismatch", "Photographed unit is not the unit sold", "Serial verification found a different device.", ("Customer photo", "Unit photographed"), ("Seller record", "Unit sold"), "favours_seller",
                       "Verified serial mismatch undermines the damage claim for this unit.", "high", [f"EV:{sv[-1]['id']}"], bool(sv[-1].get("simulated")))
        elif c_serials and s_serials and not (c_serials & s_serials):
            contra("SERIAL", "identifier_mismatch", "Photographed unit's serial number differs from the unit sold", f"Customer photo shows {', '.join(sorted(c_serials))}; seller records {', '.join(sorted(s_serials))}.",
                   ("Customer photo", "Serial " + ", ".join(sorted(c_serials))), ("Seller record", "Serial " + ", ".join(sorted(s_serials))), "unresolved",
                   "Either the wrong unit is photographed or a record is wrong; serial verification is required.", "high", [f"EV:{e['id']}" for e in cphotos + sphotos])
            missing.append(("seller_pre_dispatch_photo", "Serial numbers disagree; seller photos with serial are needed to identify the shipped unit."))
        elif c_serials and s_serials:
            F.append(finding("CON-SERIAL-OK", "verified", "Serial numbers match", "Photographed unit matches the serial recorded by the seller.", "low", [f"EV:{e['id']}" for e in cphotos]))
        # photo timestamp
        dd = parse_dt(d.get("delivered_at"))
        for e in cphotos:
            cap = parse_dt(e.get("data", {}).get("captured_at"))
            if cap and dd and cap < dd:
                contra(f"PHOTOTIME-{e['id']}", "date_inconsistency", "Damage photo was taken before the recorded delivery", f"Photo captured {cap.isoformat(sep=' ')} but delivery is recorded at {dd.isoformat(sep=' ')}.",
                       ("Photo metadata", f"Captured {cap.date()}"), ("Courier record", f"Delivered {dd.date()}"), "unresolved",
                       "Either the delivery timestamp or the photo metadata is wrong; metadata can also be edited.", "high", [f"EV:{e['id']}", dref], bool(e.get("simulated")))
    if "no_damage" in st and "damaged" not in ct:
        sstat["no_damage"] = ("supported", "Seller photos on file.") if sphotos else ("unverified", "No seller photographs on file.")
    # ---------------- refund rejected ----------------
    if "refund_rejected" in ct:
        elig = pl.get("eligibility")
        rel = [f"POL:{c}" for c in pl.get("relevant", [])]
        if elig == "eligible":
            contra("REJ", "claim_vs_policy", "Rejection inconsistent with the stated policy", "Every tested condition of the relevant clause(s) is met by the submitted evidence, yet the seller rejected the request.",
                   ("Seller", "Refund rejected"), ("Policy", ", ".join(pl["relevant"]) + " satisfied"), "favours_customer", "The rejection is not supported by the clause text supplied.", "high", [cid["refund_rejected"]] + rel)
            cstat["refund_rejected"] = ("supported", "Evidence satisfies the relevant policy clause(s).")
        elif elig == "conflict":
            contra("REJ", "claim_vs_policy", "Rejection depends on which policy clause governs", pl["conflict_detail"], ("Seller", "Refund rejected"), ("Policy", "Clauses disagree"), "unresolved",
                   "A policy owner must decide which clause applies.", "high", [cid["refund_rejected"]] + rel)
            cstat["refund_rejected"] = ("contested", "Outcome differs by clause: " + pl["conflict_detail"])
        elif elig == "ineligible":
            cstat["refund_rejected"] = ("contradicted", "At least one policy condition is not met.")
        for r in rel: links.append({"from": cid["refund_rejected"], "to": r, "relation": "supports" if elig == "eligible" else ("contradicts" if elig == "ineligible" else "unverified"), "note": "Policy evaluation: " + str(elig)})
        for e in cphotos: links.append({"from": cid["refund_rejected"], "to": f"EV:{e['id']}", "relation": "supports", "note": e.get("description", "customer photo")})
        if "rejected" in st: sstat["rejected"] = ("supported", "Rejection recorded.") if elig == "ineligible" else ("contradicted", "Not supported by policy.") if elig == "eligible" else ("unverified", "Depends on policy.")
    # ---------------- identifiers / dates ----------------
    oid = order["order_id"]
    for doc in ctx["documents"]:
        f = (doc.get("extracted") or {}).get("fields", {})
        for o in f.get("order_ids", []):
            if o != oid:
                contra(f"ID-{doc['id']}-{o}", "identifier_mismatch", "Document references a different order", f"'{doc['filename']}' mentions order {o}, but this case is for {oid}.",
                       ("Document", o), ("Case", oid), "unresolved", "Confirm the document belongs to this order.", "medium", [f"DOC:{doc['id']}"])
        known = {p["txn_id"] for p in case.get("payments", [])}
        for t in f.get("txn_ids", []):
            if known and t not in known:
                contra(f"TX-{doc['id']}-{t}", "identifier_mismatch", "Document cites a transaction not in gateway records", f"'{doc['filename']}' mentions {t}, which is absent from submitted payment records.",
                       ("Document", t), ("Gateway records", ", ".join(sorted(known))), "unresolved", "Obtain the missing gateway record or correct the reference.", "medium", [f"DOC:{doc['id']}"])
        if doc.get("kind") == "invoice" and f.get("amounts") and order.get("amount") and float(order["amount"]) not in [float(a) for a in f["amounts"]]:
            contra(f"AMT-{doc['id']}", "amount_mismatch", "Invoice amount differs from order value", f"Invoice shows {', '.join(inr(a) for a in f['amounts'])}; order value is {inr(order['amount'])}.",
                   ("Invoice", inr(f["amounts"][0])), ("Order", inr(order["amount"])), "unresolved", "Check which amount is correct.", "medium", [f"DOC:{doc['id']}"])
    od, cl = parse_dt(order.get("order_date")), parse_dt(case.get("claim_date"))
    if od and cl and cl < od:
        contra("DATE-CLAIM", "date_inconsistency", "Complaint dated before the order", "The claim date precedes the order date.", ("Customer", str(cl.date())), ("Order", str(od.date())), "unresolved", "One date is wrong.", "medium", [])
    ddt = parse_dt(d.get("delivered_at"))
    for p in case.get("payments", []):
        pt = parse_dt(p.get("timestamp"))
        if pt and ddt and pt > ddt and str(p.get("status")).lower() in ("success", "captured"):
            contra(f"DATE-PAY-{p['txn_id']}", "date_inconsistency", "Payment succeeded after delivery", f"{p['txn_id']} timestamp is later than the delivery timestamp.", ("Gateway", str(pt.date())), ("Courier", str(ddt.date())), "unresolved",
                   "Confirm the order was fulfilled before payment cleared.", "medium", [f"PAY:{p['txn_id']}", dref])
    pr = parse_dt(order.get("promised_delivery"))
    if "not_delivered" in ct and cl and pr and cl < pr and not ff.get("delivered"):
        F.append(finding("CON-EARLY", "info", "Complaint raised before the promised delivery date", f"Claim dated {cl.date()} precedes the promised delivery date {pr.date()}.", "low"))

    for c in contras:
        F.append(finding(c["id"], "concern", c["title"], f"{c['description']} Resolution: {c['resolution'].replace('_', ' ')}. {c['resolution_note']}", c["severity"], c["refs"], c["simulated"]))
    if not contras:
        F.append(finding("CON-NONE", "verified", "No contradictions detected", "Statements and records are mutually consistent on the checks performed.", "low"))
    for t in ct:
        claims.append(dict(id=cid[t], party="customer", type=t, text=CUST_TEXT.get(t, t), status=cstat[t][0], basis=cstat[t][1]))
    for t in sorted(st):
        claims.append(dict(id=sid[t], party="seller", type=t, text=SELL_TEXT.get(t, t), status=sstat[t][0], basis=sstat[t][1]))
    unresolved = [c for c in contras if c["resolution"] == "unresolved"]
    fc = sum(1 for c in contras if c["resolution"] == "favours_customer"); fs = sum(1 for c in contras if c["resolution"] == "favours_seller")
    if unresolved:
        stance, why = "inconclusive", f"{len(unresolved)} contradiction(s) remain unresolved."
    elif fc > fs: stance, why = "favours_customer", "Resolved contradictions go in the customer's favour."
    elif fs > fc: stance, why = "favours_seller", "Resolved contradictions go in the seller's favour."
    else: stance, why = "neutral", "No material contradictions."
    checks = [("Contradictions found", "flag" if contras else "pass", str(len(contras))), ("Unresolved", "flag" if unresolved else "pass", str(len(unresolved))),
              ("Claims mapped to evidence", "pass", f"{len(claims)} claims, {len(links)} links")]
    facts = dict(contradictions=contras, claims=claims, links=links, unresolved=len(unresolved), damage_independent=bool(damage_independent))
    return result("consistency", "Evidence Consistency Agent", f"{len(contras)} contradiction(s), {len(unresolved)} unresolved; {len(claims)} claims mapped.", F, checks, missing, stance, why, facts)
