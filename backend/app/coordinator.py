"""Agent 5 - Investigation Coordinator.

Orchestrates the four specialists, decides what extra evidence is needed, re-runs only the agents affected by new
evidence, and derives the recommendation from STRUCTURED findings with explicit rules. No LLM is involved in any decision."""
from __future__ import annotations
import copy, time
from datetime import datetime, timezone
from .util import parse_dt, inr, canonical, sha256_text
from .claims import detect_claims, detect_seller_claims
from .evidence_catalog import request_for
from .agents import payment, fulfilment, policy, consistency
from .agents.base import evidence_pool, of_type
from . import evidence_intel

AGENTS = [("payment", payment), ("fulfilment", fulfilment), ("policy", policy), ("consistency", consistency)]
# which agents must re-run when evidence of a given type arrives (consistency always re-runs: it depends on everything)
AFFECTS = {
    "delivery_otp": ["fulfilment", "policy"], "recipient_signature": ["fulfilment", "policy"], "delivery_photo": ["fulfilment", "policy"],
    "courier_report": ["fulfilment", "policy"], "seller_dispatch_proof": ["fulfilment", "policy"],
    "duplicate_settlement": ["payment", "policy"], "gateway_reversal": ["payment", "policy"], "gateway_confirmation": ["payment", "policy"],
    "settlement_report": ["payment", "policy"], "bank_statement": ["payment"],
    "customer_photo": ["policy"], "seller_pre_dispatch_photo": [], "courier_condition_note": [], "unboxing_video": [],
    "policy_ruling": ["policy"], "serial_verification": [], "policy_document": ["policy"],
}
OUTCOMES = {
    "REFUND_RECOMMENDED": "Refund recommended",
    "CLAIM_NOT_SUPPORTED": "Customer claim not supported by the evidence",
    "INSUFFICIENT_EVIDENCE": "Insufficient evidence to decide",
    "REFUND_EXCESS_RECOMMENDED": "Refund of the excess payment recommended",
    "NO_ACTION_REVERSAL_FOUND": "No further refund needed: duplicate already reversed",
    "SELLER_ACTION_REQUIRED": "Seller must dispatch or refund",
    "MONITOR": "No violation yet: monitor",
    "ESCALATE_CONFLICTING_EVIDENCE": "Escalate to human review: evidence conflicts",
    "ESCALATE_POLICY_CONFLICT": "Escalate to policy owner: clauses conflict",
    "REJECTION_INCONSISTENT_WITH_POLICY": "Rejection appears inconsistent with the policy",
    "REJECTION_CONSISTENT_WITH_POLICY": "Rejection appears consistent with the policy",
    "HOLD_PAYMENT_UNVERIFIED": "Hold: payment not verified",
    "REPLACEMENT_OR_REFUND_RECOMMENDED": "Replacement or refund recommended",
    "OUTSIDE_POLICY_WINDOW": "Claim appears outside the policy window",
}


def _ctx_base(case, docs):
    policy_text = case.get("policy_text", "")
    extra = "\n".join(d["text"] for d in docs if d.get("kind") == "policy" and d.get("text"))
    if extra:
        policy_text = (policy_text + "\n" + extra).strip()
    primary, claims = detect_claims(case.get("customer_claim", ""), case.get("category", "auto"))
    as_of = parse_dt(case.get("as_of")) or datetime.now(timezone.utc).replace(tzinfo=None)
    return dict(pool=evidence_pool(case, docs), documents=docs, claims=claims, primary=primary, as_of=as_of, policy_text=policy_text,
                seller_claims=detect_seller_claims(case.get("seller_response", "")), facts={})


def materialize(case):
    """Turn evidence items that represent *records* (extra payments) into payment rows, on a copy."""
    c = copy.deepcopy(case)
    for e in c.get("evidence", []):
        dta = e.get("data", {})
        if e["type"] == "duplicate_settlement":
            c.setdefault("payments", []).append(dict(txn_id=dta.get("txn_id", f"TXN-{e['id']}"), order_ref=c["order"]["order_id"], amount=float(dta.get("amount", c["order"].get("amount", 0))),
                                                    status="success", gateway_confirmation=True, timestamp=dta.get("timestamp", ""), settlement_id=dta.get("settlement_id", f"SET-{e['id']}"),
                                                    method="gateway", simulated=bool(e.get("simulated"))))
        elif e["type"] == "gateway_reversal":
            c.setdefault("payments", []).append(dict(txn_id=dta.get("txn_id", f"REV-{e['id']}"), order_ref=c["order"]["order_id"], amount=float(dta.get("amount", c["order"].get("amount", 0))),
                                                    status="reversed", gateway_confirmation=True, timestamp=dta.get("timestamp", ""), settlement_id="", simulated=bool(e.get("simulated"))))
        elif e["type"] == "gateway_confirmation":
            for p in c.get("payments", []):
                if not dta.get("txn_id") or dta["txn_id"] == p["txn_id"]:
                    p["gateway_confirmation"] = True
    return c


# ------------------------------------------------------------------ requests
def build_requests(case, agent_out, ctx):
    pool = ctx["pool"]
    have = {e["type"] for e in pool}
    reqs, seen = [], set()
    for name, out in agent_out.items():
        for code, why in out["missing"]:
            if code in seen or code in have and code not in ("policy_ruling",):
                continue
            if code == "policy_ruling" and any(e["type"] == "policy_ruling" for e in pool):
                continue
            seen.add(code)
            r = request_for(code, why)
            r["raised_by"] = name
            reqs.append(r)
    # delivery proof: any one of OTP/signature/photo/courier report resolves the gap, so tag the group
    fx = agent_out["fulfilment"]["facts"]
    if fx.get("proof_present"):
        reqs = [r for r in reqs if r["code"] not in ("delivery_otp", "recipient_signature", "delivery_photo")]
    if fx.get("address_mismatch") or fx.get("courier_finding") in ("lost", "not_delivered", "delivered_other_address", "delivered_to_other_address"):
        # the courier has already answered the question those items would answer
        reqs = [r for r in reqs if r["code"] not in ("delivery_otp", "recipient_signature", "delivery_photo", "courier_report")]
    for i, r in enumerate(reqs, 1):
        r["id"] = f"REQ-{i}"
    return reqs


# ------------------------------------------------------------------ sufficiency
def requirements(primary, f, case, ctx):
    p, fu, po, co = f["payment"], f["fulfilment"], f["policy"], f["consistency"]
    pool = ctx["pool"]
    unresolved = [c for c in co["contradictions"] if c["resolution"] == "unresolved"]
    R = lambda code, label, crit, ok, why: dict(code=code, label=label, critical=crit, satisfied=bool(ok), detail=why)
    req = [R("payment", "Payment verified by gateway", True, p["verified_paid"], "Gateway-confirmed successful transaction")]
    if primary == "not_delivered":
        req += [R("delivery_record", "Delivery record present", True, fu["record_present"], "Tracking data on file"),
                R("recipient_proof", "Recipient-level proof or courier finding", True, fu["proof_present"] or fu["courier_finding"] or not fu["delivered"], "OTP, signature, photo or courier report (not needed when parcel is undelivered)"),
                R("policy", "Policy text supplied", False, po["policy_present"], "Needed to cite clauses")]
    elif primary == "duplicate_payment":
        req += [R("distinct_settlements", "Settlement IDs distinct or reversal shown", True, not p["same_settlement"], "Separates double charge from duplicate record"),
                R("all_confirmed", "All successful records gateway-confirmed", True, p["unconfirmed"] == 0, "No unconfirmed success records"),
                R("policy", "Policy text supplied", False, po["policy_present"], "Needed to cite clauses")]
    elif primary == "not_dispatched":
        req += [R("delivery_record", "Tracking/dispatch information present", True, fu["record_present"], "Shows whether dispatch exists"),
                R("promise", "Promised dispatch date or policy window known", True, bool(case["order"].get("promised_dispatch_by")) or bool(po["relevant"]), "Needed to say whether dispatch is late"),
                R("policy", "Policy text supplied", False, po["policy_present"], "Needed to cite clauses")]
    elif primary in ("damaged", "refund_rejected"):
        req += [R("delivery_confirmed", "Delivery confirmed", True, fu["delivered"], "Condition claims presuppose receipt"),
                R("customer_photo", "Customer photographs", True, bool(of_type(pool, "customer_photo")), "Primary evidence of condition"),
                R("timing", "Delivery and claim dates known", True, bool(case.get("claim_date") and (case.get("delivery") or {}).get("delivered_at")), "Needed to test policy windows"),
                R("policy", "Policy text supplied", True, po["policy_present"], "Needed to cite clauses"),
                R("conflicts", "No unresolved contradictions", True, not unresolved, f"{len(unresolved)} unresolved")]
    else:
        req += [R("classification", "Complaint type recognised", True, False, "The complaint did not match a supported dispute type")]
    return req


def sufficiency(reqs, f):
    crit_gaps = [r for r in reqs if r["critical"] and not r["satisfied"]]
    other_gaps = [r for r in reqs if not r["critical"] and not r["satisfied"]]
    unresolved = [c for c in f["consistency"]["contradictions"] if c["resolution"] == "unresolved"]
    ok = sum(r["satisfied"] for r in reqs)
    if crit_gaps: level = "Insufficient"
    elif other_gaps or unresolved: level = "Sufficient with caveats"
    else: level = "Sufficient"
    return dict(level=level, coverage=f"{ok}/{len(reqs)}", score=round(ok / len(reqs), 2) if reqs else 0, requirements=reqs,
                method=("Evidence coverage = satisfied requirements ÷ total requirements for this dispute type. Level is 'Insufficient' if any critical requirement is unmet, "
                        "'Sufficient with caveats' if only non-critical requirements are unmet or contradictions remain, otherwise 'Sufficient'."),
                limitations=("This is a checklist of required evidence, not a probability that a recommendation is correct. It does not measure evidence authenticity or quality, and requirement lists are defined by this system's rules.")) 


# ------------------------------------------------------------------ decision
def decide(primary, f, case, ctx, reqs):
    p, fu, po, co = f["payment"], f["fulfilment"], f["policy"], f["consistency"]
    amt = float(case["order"].get("amount") or 0)
    sup, con, basis = [], [], []
    def S(t, refs=()): sup.append(dict(text=t, refs=list(refs)))
    def C(t, refs=()): con.append(dict(text=t, refs=list(refs)))
    for cl in po.get("evaluations", []):
        basis.append(dict(clause_id=cl["clause_id"], label=cl["label"], text=cl["text"], verdict=cl["verdict"], conditions=cl["conditions"]))
    out, refund, why, nxt = "INSUFFICIENT_EVIDENCE", None, "", ""
    unresolved = [c for c in co["contradictions"] if c["resolution"] == "unresolved"]
    delivered_ref = f"DEL:{(case.get('delivery') or {}).get('tracking_id') or 'record'}"
    if primary == "not_delivered":
        if not p["verified_paid"]:
            out, why, nxt = "HOLD_PAYMENT_UNVERIFIED", "Payment is not verified, so there is nothing to refund yet.", "Obtain gateway confirmation, then re-run."
        elif fu["courier_finding"] in ("lost", "not_delivered") or fu["address_mismatch"] or fu["status"] in ("returned", "lost"):
            out, refund = "REFUND_RECOMMENDED", p["net_paid"]
            why = "Courier evidence shows the parcel did not reach the customer's address, so the delivered scan cannot be relied on."
            nxt = f"Reviewer to approve a refund of {inr(refund)} and the seller/courier to settle liability."
            C("Seller states delivery was completed", [delivered_ref]); S("Courier evidence contradicts delivery to the shipping address", [delivered_ref])
        elif fu["delivered"] and fu["proof_present"]:
            out, why = "CLAIM_NOT_SUPPORTED", "Delivery is backed by recipient-level proof, which the customer's statement does not outweigh."
            nxt = "Reviewer to confirm, and ask the customer to explain the proof (e.g. who holds the OTP)."
            S("Recipient-level proof: " + ", ".join(fu["proofs"]), [delivered_ref]); C("Customer states the parcel never arrived")
        elif fu["delivered"]:
            out, why = "INSUFFICIENT_EVIDENCE", "The courier scan says delivered, but nothing identifies who received the parcel. Neither the customer nor the seller is established, so no one is blamed."
            nxt = "Request recipient proof or a courier investigation (listed below), hold any refund decision, and re-run when it arrives."
            S("Payment verified", [f"PAY:{x['txn_id']}" for x in case.get("payments", [])]); S("Customer consistently denies receipt")
            C("Delivered scan has no OTP, signature or photograph", [delivered_ref]); C("Seller asserts delivery without recipient proof")
        else:
            out, refund = "REFUND_RECOMMENDED", p["net_paid"]
            why = f"Tracking status is '{fu['status']}', so delivery is not established."
            nxt = "Reviewer to approve a refund or ask the seller to complete delivery."
            S(f"Tracking status is '{fu['status']}'", [delivered_ref])
    elif primary == "duplicate_payment":
        if p["duplicate_candidate"] and not p["unconfirmed"]:
            out, refund = "REFUND_EXCESS_RECOMMENDED", p["duplicate_excess"]
            why = "The gateway confirms more than one successful payment with distinct settlements; the excess is not owed for this order."
            nxt = f"Reviewer to approve refund of {inr(refund)} to the original payment method."
            S(f"Net verified payments {inr(p['net_paid'])} exceed order value {inr(amt)}", [f"PAY:{x['txn_id']}" for x in case['payments']])
        elif p["already_reversed"]:
            out, why, nxt = "NO_ACTION_REVERSAL_FOUND", "A reversal brings the net amount back to the order value.", "Confirm the reversal reached the customer; close the case."
            S("Reversal recorded in gateway data")
        elif p["same_settlement"]:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "Successful records share a settlement ID. This may be one charge recorded twice, not a double charge.", "Request the gateway settlement report."
            C("Settlement IDs overlap")
        elif p["unconfirmed"]:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "At least one successful record lacks gateway confirmation.", "Request gateway confirmation."
        else:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "Only one successful payment exists in gateway records; the second debit the customer describes is not established.", "Request the customer's bank statement."
            C("Gateway shows a single successful payment")
    elif primary == "not_dispatched":
        if not p["verified_paid"]:
            out, why, nxt = "HOLD_PAYMENT_UNVERIFIED", "Payment is not verified.", "Obtain gateway confirmation."
        elif fu["dispatched"]:
            out, why, nxt = "CLAIM_NOT_SUPPORTED", "A dispatch is on record, so the customer's claim that nothing was shipped is not supported.", "Share tracking with the customer."
            C("Customer says nothing was dispatched")
        else:
            pw = [e for e in po.get("evaluations", []) if any("No dispatch within" in c["text"] for c in e["conditions"])]
            late = bool(fu.get("overdue_dispatch")) or any(e["verdict"] == "met" for e in pw)
            if late:
                out, refund = "SELLER_ACTION_REQUIRED", p["net_paid"]
                src = ("policy " + ", ".join(e["label"] for e in pw if e["verdict"] == "met")) if any(e["verdict"] == "met" for e in pw) else f"the promised dispatch date {case['order'].get('promised_dispatch_by')}"
                why = f"Payment is verified and no dispatch exists beyond {src}."
                nxt = f"Give the seller a deadline to dispatch with proof; if missed, refund {inr(refund)}."
                S("Payment verified by gateway"); S(f"No dispatch evidence after {fu['days_since_payment']} days")
            else:
                out, why, nxt = "MONITOR", "No dispatch yet, but the promised date or policy window has not been shown to be exceeded.", "Re-check after the promised date."
    elif primary == "damaged":
        indep = co["damage_independent"]
        cph = of_type(ctx["pool"], "customer_photo")
        win = [e for e in po.get("evaluations", []) if any(c["text"].startswith("Reported within") for c in e["conditions"])]
        if not fu["delivered"]:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "Delivery is not established.", "Resolve delivery first."
        elif not cph:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "No customer photographs were supplied.", "Request photographs."
        elif unresolved:
            out = "ESCALATE_CONFLICTING_EVIDENCE"
            why = "Submitted photographs and descriptions from the two sides conflict, and no independent record of the item's condition exists. The system will not choose between them."
            nxt = "Reviewer to obtain independent condition evidence and serial verification (listed below) before deciding."
            for c in unresolved: C(c["title"], c["refs"])
            S("Customer submitted photographs", [f"EV:{e['id']}" for e in cph])
        elif win and all(e["verdict"] == "unmet" for e in win):
            out, why, nxt = "OUTSIDE_POLICY_WINDOW", "The claim was reported after the policy window.", "Reviewer to confirm and consider goodwill exceptions."
        else:
            out, refund = "REPLACEMENT_OR_REFUND_RECOMMENDED", p["net_paid"]
            why = "Damage is supported by customer photographs, no conflicting evidence remains, and the policy window is satisfied."
            nxt = "Reviewer to approve replacement or refund per policy."
            S("Customer photographs on file", [f"EV:{e['id']}" for e in cph])
    elif primary == "refund_rejected":
        el = po["eligibility"]
        if not po["policy_present"]:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", "Without the policy the rejection cannot be assessed.", "Request the policy document."
        elif el == "conflict":
            out = "ESCALATE_POLICY_CONFLICT"
            why = "The outcome depends on which clause governs. " + po["conflict_detail"] + ". The policy does not say which applies, so a policy owner must decide."
            nxt = "Reviewer / policy owner to rule on clause applicability; the simulator shows how each ruling changes the result."
            for e in po["evaluations"]:
                (S if e["verdict"] == "met" else C)(f"{e['label']}: {e['verdict']}", [f"POL:{e['clause_id']}"])
        elif el == "eligible":
            out, refund = "REJECTION_INCONSISTENT_WITH_POLICY", p["net_paid"]
            why = "The submitted evidence satisfies every tested condition of the relevant clause(s); the stated rejection is not supported by the policy text."
            nxt = "Reviewer to ask the seller to justify the rejection or overturn it."
            for e in po["evaluations"]:
                if e["verdict"] == "met": S(f"{e['label']} satisfied", [f"POL:{e['clause_id']}"])
        elif el == "ineligible":
            out, why, nxt = "REJECTION_CONSISTENT_WITH_POLICY", "At least one condition of the relevant clause is not met.", "Reviewer to confirm and explain the clause to the customer."
            for e in po["evaluations"]:
                if e["verdict"] == "unmet": C(f"{e['label']} not satisfied", [f"POL:{e['clause_id']}"])
        else:
            out, why, nxt = "INSUFFICIENT_EVIDENCE", f"Policy evaluation is '{el}'.", "Supply the missing evidence listed below."
    else:
        out, why, nxt = "INSUFFICIENT_EVIDENCE", "The complaint could not be matched to a supported dispute type.", "A reviewer should classify the dispute manually."
    if po["eligibility"] == "eligible" and primary != "refund_rejected": S("Policy conditions satisfied", [f"POL:{x}" for x in po["relevant"]])
    for c in unresolved:
        if not any(c["title"] == x["text"] for x in con): C(c["title"], c["refs"])
    return dict(outcome=out, headline=OUTCOMES[out], rationale=why, next_action=nxt, recommended_amount=refund, supporting=sup, contradicting=con, policy_basis=basis)


# ------------------------------------------------------------------ graph
COLS = {"party": -1, "claim": 0, "evidence": 1, "policy": 2, "issue": 3, "recommendation": 4}


def build_graph(case, f, claims, contras, reqs, rec, agent_out, doc_analysis=None):
    nodes, edges, rows = {}, [], {k: 0 for k in COLS}
    def N(nid, kind, label, sub="", sev="", sim=False):
        if nid in nodes: return
        key = {"contradiction": "issue", "missing": "issue", "doc_conflict": "issue", "policy": "policy", "recommendation": "recommendation",
               "customer": "party", "seller": "party", "order": "party"}.get(kind, "evidence")
        col = COLS[key]
        nodes[nid] = dict(id=nid, kind=kind, label=label, sub=sub, severity=sev, simulated=sim, position=dict(x=col * 330, y=rows[key] * 118))
        rows[key] += 1
    def Nc(c):
        nid = c["id"]; party = c["party"]
        nodes[nid] = dict(id=nid, kind=f"claim_{party}", label=c["text"], sub=f"{c['status']} — {c['basis']}", severity="", simulated=False, position=dict(x=0, y=rows["claim"] * 118)); rows["claim"] += 1
    o = case.get("order", {}); cu = case.get("customer", {})
    N("CUSTOMER", "customer", cu.get("name") or "Customer", "customer")
    N(f"ORDER:{o.get('order_id')}", "order", f"Order {o.get('order_id')}", f"{inr(o.get('amount'))} · {o.get('item', '')}"[:70])
    N("SELLER", "seller", o.get("seller") or "Seller", "seller")
    edges.append(dict(source="CUSTOMER", target=f"ORDER:{o.get('order_id')}", relation="placed"))
    edges.append(dict(source="SELLER", target=f"ORDER:{o.get('order_id')}", relation="sold"))
    for c in claims: Nc(c)
    for p in case.get("payments", []):
        N(f"PAY:{p['txn_id']}", "payment", f"Payment {p['txn_id']}", f"{inr(p['amount'])} · {p['status']}" + ("" if p.get("gateway_confirmation") else " · unconfirmed"), sim=bool(p.get("simulated")))
    d = case.get("delivery")
    if d: N(f"DEL:{d.get('tracking_id') or 'record'}", "delivery", f"Delivery {d.get('tracking_id') or ''}".strip(), f"{d.get('status')} · proof: {', '.join(f['fulfilment']['proofs']) or 'none'}")
    for e in agent_out_pool(case):
        N(f"EV:{e['id']}", "evidence", e["type"].replace("_", " ").capitalize(), (e.get("description") or "")[:70], sim=bool(e.get("simulated")))
    for dc in f.get("_docs", []):
        N(f"DOC:{dc['id']}", "evidence", dc["filename"], dc.get("kind", ""))
    for e in f["policy"].get("evaluations", []):
        N(f"POL:{e['clause_id']}", "policy", e["label"], e["verdict"] + " — " + e["text"][:70])
    for x in contras:
        N(x["id"], "contradiction", x["title"], x["resolution"].replace("_", " "), x["severity"], x.get("simulated", False))
        for r in x["refs"]:
            if r in nodes: edges.append(dict(source=r, target=x["id"], relation="involved"))
    for r in reqs:
        N(f"REQ:{r['code']}", "missing", r["title"], "requested from " + r["from"], "medium")
    for dc in (doc_analysis or {}).get("conflicts", []):
        N(dc["id"], "doc_conflict", dc["title"], dc["detail"][:90], dc["severity"])
        for src in dc["sources"]:
            if src.get("document_id"): edges.append(dict(source=f"DOC:{src['document_id']}", target=dc["id"], relation="conflicts_with", note=f"p.{src['page']} l.{src['line']}"))
    N("REC", "recommendation", rec["headline"], rec["rationale"][:110], "")
    nodes["REC"]["position"] = dict(x=4 * 330, y=max(0, (max(rows.values()) - 1) * 59))
    for l in f["consistency"]["links"]:
        if l["from"] in nodes and l["to"] in nodes: edges.append(dict(source=l["from"], target=l["to"], relation=l["relation"], note=l.get("note", "")))
    oid = f"ORDER:{o.get('order_id')}"
    for p in case.get("payments", []): edges.append(dict(source=oid, target=f"PAY:{p['txn_id']}", relation="paid_by"))
    if d: edges.append(dict(source=oid, target=f"DEL:{d.get('tracking_id') or 'record'}", relation="shipped_via"))
    for c in claims: edges.append(dict(source="CUSTOMER" if c["party"] == "customer" else "SELLER", target=c["id"], relation="asserts"))
    for dc in f.get("_docs", []): edges.append(dict(source=f"DOC:{dc['id']}", target=oid, relation="evidence_for"))
    for x in contras: edges.append(dict(source=x["id"], target="REC", relation="drives"))
    for r in reqs: edges.append(dict(source=f"REQ:{r['code']}", target="REC", relation="blocks"))
    for e in f["policy"].get("evaluations", []): edges.append(dict(source=f"POL:{e['clause_id']}", target="REC", relation="governs"))
    for i, e in enumerate(edges): e["id"] = f"e{i}"
    ids = set(nodes)
    edges = [e for e in edges if e["source"] in ids and e["target"] in ids]
    return dict(nodes=list(nodes.values()), edges=edges)


def agent_out_pool(case):
    return [e for e in case.get("evidence", []) if e["type"] not in ("duplicate_settlement", "gateway_reversal", "gateway_confirmation")]


# ------------------------------------------------------------------ entry point
def investigate(case, docs=None, previous=None, changed_types=None):
    docs = docs or []
    case_m = materialize(case)
    ctx = _ctx_base(case_m, docs)
    t0 = time.perf_counter()
    trace = [dict(step="plan", text=f"Classified complaint as '{ctx['primary']}'" + (f" (also: {', '.join(c['type'] for c in ctx['claims'] if c['type'] != ctx['primary'])})" if len(ctx['claims']) > 1 else "") +
                  f"; seller statements detected: {', '.join(c['type'] for c in ctx['seller_claims']) or 'none'}.")]
    rerun = None
    if previous and changed_types is not None:
        rerun = {"consistency"}
        for t in changed_types: rerun.update(AFFECTS.get(t, ["payment", "fulfilment", "policy"]))
        trace.append(dict(step="rerun", text="New evidence of type " + ", ".join(changed_types) + f" → re-running {', '.join(sorted(rerun))}; reusing earlier output for the others."))
    agent_out, timing = {}, {}
    for name, mod in AGENTS:
        if rerun is not None and name not in rerun and name in previous["agents"]:
            agent_out[name] = previous["agents"][name]; timing[name] = 0; ctx["facts"][name] = agent_out[name]["facts"]
            trace.append(dict(step=name, text=f"Reused previous {name} findings (unaffected by new evidence)."))
            continue
        s = time.perf_counter()
        try:
            out = mod.run(case_m, ctx)
        except Exception as ex:  # an agent failure must not hide the others
            out = dict(agent=name, title=name.title() + " Agent", summary=f"Agent failed: {ex}", findings=[dict(id=f"{name}-ERR", kind="concern", title="Agent error", detail=str(ex), severity="high", refs=[], simulated=False)],
                       checks=[], missing=[], stance="inconclusive", stance_reason="Agent error", facts={})
        timing[name] = round((time.perf_counter() - s) * 1000, 2)
        agent_out[name] = out; ctx["facts"][name] = out["facts"]
        trace.append(dict(step=name, text=f"{out['title']}: {out['summary']}"))
        if name == "fulfilment" and ctx["facts"]["fulfilment"].get("delivered") and not ctx["facts"]["fulfilment"].get("proof_present"):
            trace.append(dict(step="coordinator", text="Delivered scan has no recipient proof → policy and consistency agents will test the absence of proof, and an evidence request will be raised."))
        if name == "payment" and not ctx["facts"]["payment"].get("verified_paid"):
            trace.append(dict(step="coordinator", text="Payment unverified → downstream conclusions are limited until gateway confirmation arrives."))
    for n, o in agent_out.items(): o["duration_ms"] = timing.get(n, 0); o["reused"] = timing.get(n) == 0 and rerun is not None and n not in (rerun or [])
    f = {n: agent_out[n]["facts"] for n in agent_out}; f["_docs"] = docs
    reqs = build_requests(case_m, agent_out, ctx)
    trace.append(dict(step="requests", text=f"{len(reqs)} evidence request(s) derived from agent gaps: {', '.join(r['code'] for r in reqs) or 'none'}."))
    rq = requirements(ctx["primary"], f, case_m, ctx)
    suff = sufficiency(rq, f)
    rec = decide(ctx["primary"], f, case_m, ctx, reqs)
    rec["sufficiency"] = suff
    rec["requires_human_review"] = True
    pf = f["payment"]
    rec["secondary"] = ([f"Separate issue: gateway records show {inr(pf['net_paid'])} paid against an order value of {inr(pf['order_amount'])}. The excess of {inr(pf['duplicate_excess'])} may be refundable regardless of how the main dispute ends."]
                        if ctx["primary"] != "duplicate_payment" and pf.get("duplicate_candidate") else [])
    stances = {n: dict(stance=o["stance"], reason=o["stance_reason"]) for n, o in agent_out.items()}
    distinct = {s["stance"] for s in stances.values() if s["stance"] not in ("neutral",)}
    rec["disagreements"] = ([dict(text="Specialist agents do not agree: " + "; ".join(f"{n} → {s['stance'].replace('_', ' ')}" for n, s in stances.items() if s['stance'] != 'neutral') + ". The recommendation reports this rather than averaging it away.")]
                            if len(distinct) > 1 else [])
    rec["stances"] = stances
    trace.append(dict(step="decision", text=f"Outcome {rec['outcome']} · evidence {suff['level']} ({suff['coverage']} requirements)."))
    contras = f["consistency"]["contradictions"]
    evidence_intel.attach_provenance(contras, docs)
    doc_analysis = evidence_intel.analyze(case_m, docs, ctx["primary"], {e["type"] for e in ctx["pool"]})
    if doc_analysis["conflicts"] or doc_analysis["duplicates"]:
        trace.append(dict(step="documents", text=f"Document analysis: {len(doc_analysis['conflicts'])} document conflict(s), {len(doc_analysis['duplicates'])} duplicate pair(s) flagged for the reviewer."))
    explain = explainability(agent_out, ctx, reqs, contras)
    graph = build_graph(case_m, f, f["consistency"]["claims"], contras, reqs, rec, agent_out, doc_analysis)
    simulated_used = any(e.get("simulated") for e in case_m.get("evidence", []))
    result = dict(primary_claim=ctx["primary"], claims=f["consistency"]["claims"], agents=agent_out, contradictions=contras, evidence_requests=reqs,
                  recommendation=rec, graph=graph, trace=trace, explainability=explain, document_analysis=doc_analysis, simulated=simulated_used, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  engine=dict(decision="rule-based", agents="rule-based", total_ms=round((time.perf_counter() - t0) * 1000, 2)))
    return result


def diff(base, new):
    bc, nc = {c["id"]: c for c in base["contradictions"]}, {c["id"]: c for c in new["contradictions"]}
    br, nr = {r["code"] for r in base["evidence_requests"]}, {r["code"] for r in new["evidence_requests"]}
    changes = []
    for k, c in nc.items():
        if k not in bc: changes.append(dict(kind="contradiction_added", text=f"New contradiction: {c['title']}"))
        elif bc[k]["resolution"] != c["resolution"]: changes.append(dict(kind="contradiction_changed", text=f"{c['title']}: {bc[k]['resolution'].replace('_', ' ')} → {c['resolution'].replace('_', ' ')}"))
    for k, c in bc.items():
        if k not in nc: changes.append(dict(kind="contradiction_removed", text=f"Contradiction no longer present: {c['title']}"))
    for r in sorted(br - nr): changes.append(dict(kind="request_resolved", text=f"No longer needed: {r.replace('_', ' ')}"))
    for r in sorted(nr - br): changes.append(dict(kind="request_added", text=f"Newly needed: {r.replace('_', ' ')}"))
    for n in ("payment", "fulfilment", "policy"):  # consistency findings are covered by the contradiction diff above
        bf = {f["id"]: f for f in base["agents"][n]["findings"]}; nf = {f["id"]: f for f in new["agents"][n]["findings"]}
        for k, f in nf.items():
            if k not in bf: changes.append(dict(kind="finding_added", text=f"{n.capitalize()} agent: {f['title']}"))
        for k, f in bf.items():
            if k not in nf: changes.append(dict(kind="finding_removed", text=f"{n.capitalize()} agent no longer reports: {f['title']}"))
        if base["agents"][n]["stance"] != new["agents"][n]["stance"]:
            changes.append(dict(kind="stance_changed", text=f"{n.capitalize()} agent stance: {base['agents'][n]['stance'].replace('_', ' ')} → {new['agents'][n]['stance'].replace('_', ' ')}"))
    for s in new["recommendation"].get("secondary", []):
        if s not in base["recommendation"].get("secondary", []): changes.append(dict(kind="secondary_issue", text=s))
    bo, no = base["recommendation"], new["recommendation"]
    return dict(outcome_changed=bo["outcome"] != no["outcome"], before=dict(outcome=bo["outcome"], headline=bo["headline"], sufficiency=bo["sufficiency"]["level"], coverage=bo["sufficiency"]["coverage"], amount=bo["recommended_amount"]),
                after=dict(outcome=no["outcome"], headline=no["headline"], sufficiency=no["sufficiency"]["level"], coverage=no["sufficiency"]["coverage"], amount=no["recommended_amount"]), changes=changes,
                explanation=_explain(bo, no, changes))


def _explain(bo, no, changes):
    if bo["outcome"] == no["outcome"]:
        s = f"The recommendation stays '{no['headline']}'."
        if bo["sufficiency"]["level"] != no["sufficiency"]["level"]: s += f" Evidence sufficiency moves from {bo['sufficiency']['level']} to {no['sufficiency']['level']}."
        return s + (" Changes: " + "; ".join(c["text"] for c in changes) + "." if changes else " The hypothetical evidence does not change any finding.")
    return (f"The recommendation changes from '{bo['headline']}' to '{no['headline']}'. Reason: {no['rationale']} "
            + ("Key changes: " + "; ".join(c["text"] for c in changes) + "." if changes else ""))


# ------------------------------------------------------------------ explainability
AGENT_INPUTS = {
    "payment": "gateway payment records, settlement IDs, reversals",
    "fulfilment": "delivery record, courier scans, proof-of-delivery flags, courier reports, dispatch proof",
    "policy": "policy text (case + uploaded policy documents), dates, delivery proof, photographs",
    "consistency": "customer and seller statements, every other agent's facts, photographs, serial numbers",
}


def explainability(agent_out, ctx, reqs, contras):
    """Per-agent account of what was examined, which rules ran, what is missing and how firm the finding is.

    The confidence value is a rule-derived label, not a probability."""
    out = {}
    for name, o in agent_out.items():
        checks = [dict(rule=c[0], result=c[1], detail=c[2]) for c in o.get("checks", [])]
        refs = sorted({r for fnd in o.get("findings", []) for r in fnd.get("refs", [])})
        missing = [dict(code=code, why=why) for code, why in o.get("missing", [])]
        failed = [c for c in checks if c["result"] in ("fail", "flag")]
        if o.get("stance") == "inconclusive" or any(fd.get("severity") == "high" and fd.get("kind") == "missing" for fd in o.get("findings", [])):
            conf, why = "low", "inconclusive stance or high-severity missing evidence"
        elif missing or failed:
            conf, why = "medium", "some checks flagged or evidence missing"
        else:
            conf, why = "high", "all checks passed and nothing is missing"
        out[name] = dict(agent=o.get("title", name), executed=not o.get("reused", False), reused=bool(o.get("reused")),
                         inputs=AGENT_INPUTS.get(name, ""), evidence_examined=refs, rules_applied=checks,
                         discoveries=[dict(title=fd["title"], kind=fd["kind"], severity=fd["severity"]) for fd in o.get("findings", [])],
                         reasoning=o.get("stance_reason", ""), stance=o.get("stance"), missing=missing,
                         confidence=conf, confidence_basis=why + ". Rule-derived label, not a probability.",
                         human_review_required=True, duration_ms=o.get("duration_ms", 0))
    unresolved = [c["title"] for c in contras if c["resolution"] == "unresolved"]
    out["coordinator"] = dict(agent="Investigation Coordinator", executed=True, reused=False,
                              inputs="all specialist outputs", evidence_examined=[], rules_applied=[],
                              discoveries=[], reasoning="Applies per-dispute-type decision rules to structured findings.",
                              unresolved_questions=unresolved + [r["title"] + " not yet supplied" for r in reqs],
                              confidence="low" if unresolved or reqs else "medium",
                              confidence_basis="Lowered by unresolved contradictions and open evidence requests. Rule-derived label, not a probability.",
                              human_review_required=True, missing=[dict(code=r["code"], why=r["why"]) for r in reqs], duration_ms=0)
    return out
