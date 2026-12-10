"""Agent 3 - Policy Interpretation.

Only clauses that literally exist in the supplied policy text are ever cited. The agent parses the text into
clauses, finds those relevant to the claim types, and evaluates simple, explicit conditions (time windows,
photographic evidence, proof of delivery, gateway verification) against structured case facts."""
from __future__ import annotations
import re
from ..util import days_between, parse_dt
from .base import finding, result, of_type

TOPICS = {
    "non_delivery": r"not (been )?deliver|non[- ]?delivery|not received|proof of delivery|undelivered|delivery dispute|marked (as )?delivered",
    "duplicate": r"duplicate|double charge|charged twice|excess (amount|payment)|multiple (charges|payments)",
    "dispatch": r"dispatch|\bship(ped|ment|ping)?\b",
    "damage": r"damag|defect|broken|faulty|not working|malfunction",
    "return": r"return window|\breturns?\b|return period",
    "refund": r"refund",
    "rejection": r"reject|\bden(y|ied)\b|declin|not eligible|ineligible",
}
CLAIM_TOPICS = {"not_delivered": ["non_delivery"], "duplicate_payment": ["duplicate"], "not_dispatched": ["dispatch"],
                "damaged": ["damage", "return"], "refund_rejected": ["damage", "return", "refund"]}
NUM = re.compile(r"^\s*(?:(?:clause|section)\s+)?(\d+(?:\.\d+)*)[\.\):\-]?\s+(\S.*)$", re.I)
DAYS = re.compile(r"(\d+)\s*(?:\(\w+\)\s*)?(?:business |working |calendar )?days?", re.I)
PROCESSING = re.compile(r"(processed|credited|issued|initiated|resolved|reviewed|responded)\s+within|within\s+\d+\s*(business |working )?days?\s+(of|after)\s+(verification|approval|receipt)", re.I)


def parse_clauses(text: str) -> list[dict]:
    clauses, cur = [], None
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        m = NUM.match(line)
        if m:
            cur = {"id": m.group(1), "label": f"Clause {m.group(1)}", "text": m.group(2).strip()}
            clauses.append(cur)
        elif cur:
            cur["text"] += " " + line.strip()
    if not clauses and (text or "").strip():
        for i, para in enumerate([p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()], 1):
            clauses.append({"id": f"P{i}", "label": f"Paragraph {i}", "text": " ".join(para.split())})
    for c in clauses:
        t = c["text"]
        c["topics"] = [k for k, rx in TOPICS.items() if re.search(rx, t, re.I)]
        c["days"] = [int(x) for x in DAYS.findall(t)]
        c["processing"] = bool(PROCESSING.search(t))
        c["needs_photo"] = bool(re.search(r"photo|image|video|picture", t, re.I))
        c["needs_pod"] = bool(re.search(r"proof of delivery|otp|signature", t, re.I))
        c["discretion"] = bool(re.search(r"discretion|may (be )?(reject|den|decline)|reasonable|unless|subject to", t, re.I))
    return clauses


def _verdict(conds):
    st = [c["status"] for c in conds]
    if not conds: return "informational"
    if "unmet" in st: return "unmet"
    if "missing" in st or "unknown" in st: return "incomplete"
    return "met"


def run(case, ctx):
    pol_text = ctx["policy_text"]
    claims = {c["type"] for c in ctx["claims"]}
    pool, pf, ff = ctx["pool"], ctx["facts"].get("payment", {}), ctx["facts"].get("fulfilment", {})
    F, missing, checks = [], [], []
    facts = dict(policy_present=bool(pol_text.strip()), clauses=[], relevant=[], evaluations=[], eligibility="no_policy", conflict=False,
                 conflict_detail="", ambiguities=[], ruled_out=[])
    if not facts["policy_present"]:
        F.append(finding("POL-0", "missing", "No policy text supplied", "No refund or return policy was provided, so no clause can be cited or evaluated. Policy terms are never assumed.", "high"))
        missing.append(("policy_document", "Policy text was not provided."))
        return result("policy", "Policy Interpretation Agent", "No policy available; nothing evaluated.", F, [("Policy supplied", "fail", "none")], missing,
                      "inconclusive", "Without a policy no clause supports either side.", facts)
    clauses = parse_clauses(pol_text)
    facts["clauses"] = [{k: c[k] for k in ("id", "label", "text", "topics", "days")} for c in clauses]
    ruled = {str(e["data"].get("clause")): e for e in of_type(pool, "policy_ruling") if e.get("data", {}).get("applies") is False}
    topics = {t for c in claims for t in CLAIM_TOPICS.get(c, [])}
    relevant = [c for c in clauses if set(c["topics"]) & topics and not c["id"] == "x"]
    delivered_at = (case.get("delivery") or {}).get("delivered_at")
    claim_gap = days_between(delivered_at, case.get("claim_date")) if delivered_at and case.get("claim_date") else None
    has_photo = bool(of_type(pool, "customer_photo"))
    evals = []
    for c in relevant:
        sim = c["id"] in ruled and ruled[c["id"]].get("simulated")
        if c["id"] in ruled:
            facts["ruled_out"].append(c["id"])
            F.append(finding(f"POL-RULED-{c['id']}", "info", f"{c['label']} excluded by reviewer ruling",
                             f"A reviewer ruled that {c['label']} does not apply to this case.", "low", [f"POL:{c['id']}"], bool(sim)))
            continue
        conds = []
        tp = set(c["topics"])
        if c["processing"]:
            pass
        elif c["days"] and tp & {"damage", "return"} and ("damaged" in claims or "refund_rejected" in claims):
            n = min(c["days"])
            if claim_gap is None:
                conds.append(dict(text=f"Reported within {n} days of delivery", status="unknown", basis="Delivery date or claim date is missing."))
            else:
                ok = claim_gap <= n + 0.001
                conds.append(dict(text=f"Reported within {n} days of delivery", status="met" if ok else "unmet",
                                  basis=f"Reported {claim_gap:.1f} days after delivery."))
        elif c["days"] and "dispatch" in tp and "not_dispatched" in claims:
            n = min(c["days"]); dsp = ff.get("days_since_payment")
            if ff.get("dispatched"):
                conds.append(dict(text=f"No dispatch within {n} days", status="unmet", basis="A dispatch is on record."))
            elif dsp is None:
                conds.append(dict(text=f"No dispatch within {n} days", status="unknown", basis="Payment timestamp missing."))
            else:
                conds.append(dict(text=f"No dispatch within {n} days", status="met" if dsp > n else "unmet", basis=f"{dsp} days since payment, no dispatch."))
        if c["needs_photo"] and tp & {"damage", "return"} and ("damaged" in claims or "refund_rejected" in claims):
            conds.append(dict(text="Photographic/video evidence submitted", status="met" if has_photo else "missing",
                              basis="Customer photographs are on file." if has_photo else "No customer photographs on file."))
        if c["needs_pod"] and "non_delivery" in tp and "not_delivered" in claims:
            if not ff.get("delivered"):
                conds.append(dict(text="No recipient-level proof of delivery", status="met", basis=f"Delivery status is '{ff.get('status')}'."))
            else:
                conds.append(dict(text="No recipient-level proof of delivery", status="unmet" if ff.get("proof_present") else "met",
                                  basis="Proof present: " + ", ".join(ff.get("proofs", [])) if ff.get("proof_present") else "Delivered scan has no OTP, signature or photograph."))
        if "non_delivery" in tp and "not_delivered" in claims and re.search(r"investigation", c["text"], re.I):
            cf = ff.get("courier_finding")
            if cf in ("lost", "not_delivered", "delivered_other_address", "delivered_to_other_address"):
                conds.append(dict(text="Courier investigation did not establish delivery to the customer", status="met", basis=f"Courier finding: {cf}."))
            elif cf == "delivered_to_customer":
                conds.append(dict(text="Courier investigation did not establish delivery to the customer", status="unmet", basis="Courier investigation confirms delivery to the customer."))
            else:
                conds.append(dict(text="Courier investigation did not establish delivery to the customer", status="missing", basis="No courier investigation has been submitted yet."))
        if "duplicate" in tp and "duplicate_payment" in claims and not c["processing"]:
            if pf.get("duplicate_candidate") and not pf.get("unconfirmed"):
                conds.append(dict(text="Duplicate charge verified by gateway", status="met", basis=f"Excess of {pf.get('duplicate_excess')} confirmed."))
            elif pf.get("same_settlement") or pf.get("unconfirmed"):
                conds.append(dict(text="Duplicate charge verified by gateway", status="unknown", basis="Settlement overlap or unconfirmed record."))
            else:
                conds.append(dict(text="Duplicate charge verified by gateway", status="unmet", basis="Gateway shows no second confirmed charge."))
        ev = dict(clause_id=c["id"], label=c["label"], text=c["text"], conditions=conds, verdict=_verdict(conds), discretion=c["discretion"], topics=c["topics"],
                  days=c["days"], simulated=False)
        evals.append(ev)
        if c["discretion"]:
            facts["ambiguities"].append(c["id"])
            F.append(finding(f"POL-AMB-{c['id']}", "concern", f"{c['label']} contains discretionary wording",
                             "Wording such as 'may', 'reasonable', 'unless' or 'subject to' leaves the outcome to interpretation; a human must decide.", "medium", [f"POL:{c['id']}"]))
    facts["relevant"] = [e["clause_id"] for e in evals]
    facts["evaluations"] = evals
    # --- conflict detection: window clauses with different day limits and different verdicts
    wins = [e for e in evals if any(c["text"].startswith("Reported within") for c in e["conditions"])]
    if len({min(e["days"]) for e in wins}) > 1:
        verdicts = {e["verdict"] for e in wins}
        facts["conflict"] = True
        desc = "; ".join(f"{e['label']}: {min(e['days'])} days → {e['verdict']}" for e in wins)
        facts["conflict_detail"] = desc
        F.append(finding("POL-CONFLICT", "concern", "Conflicting time limits in policy", f"Relevant clauses state different reporting windows ({desc}). The policy does not say which governs.", "high",
                         [f"POL:{e['clause_id']}" for e in wins]))
        if verdicts == {"met"}:
            facts["conflict"] = False   # outcome identical under every clause
    # --- eligibility
    if not evals:
        facts["eligibility"] = "no_applicable_clause"
        F.append(finding("POL-NONE", "info", "No clause matches this claim type", "The policy was parsed but contains no clause on the topics raised in this dispute.", "medium"))
    else:
        v = [e["verdict"] for e in evals if e["verdict"] != "informational"]
        if facts["conflict"]: facts["eligibility"] = "conflict"
        elif "unmet" in v: facts["eligibility"] = "ineligible"
        elif v and all(x == "met" for x in v): facts["eligibility"] = "eligible"
        elif v: facts["eligibility"] = "incomplete"
        else: facts["eligibility"] = "informational"
    for e in evals:
        sev = "low" if e["verdict"] in ("met", "informational") else "medium"
        kind = "verified" if e["verdict"] == "met" else ("info" if e["verdict"] == "informational" else "concern")
        det = " ".join(f"[{c['status'].upper()}] {c['text']} — {c['basis']}" for c in e["conditions"]) or "Informational clause; no testable condition."
        F.append(finding(f"POL-{e['clause_id']}", kind, f"{e['label']}: {e['verdict']}", f"“{e['text']}” {det}", sev, [f"POL:{e['clause_id']}"]))
        for c in e["conditions"]:
            if c["status"] == "missing" and "photo" in c["text"].lower():
                missing.append(("customer_photo", f"{e['label']} requires photographic evidence."))
    if facts["conflict"]:
        missing.append(("policy_ruling", facts["conflict_detail"]))
    checks = [("Policy parsed", "pass", f"{len(clauses)} clause(s)"), ("Relevant clauses", "pass" if evals else "fail", ", ".join(facts["relevant"]) or "none"),
              ("Conflicts", "flag" if facts["conflict"] else "pass", facts["conflict_detail"] or "none"), ("Eligibility", "info", facts["eligibility"])]
    stance = {"eligible": ("favours_customer", "Every tested condition of the relevant clauses is met."),
              "ineligible": ("favours_seller", "At least one condition of a relevant clause is not met."),
              "conflict": ("inconclusive", "Relevant clauses conflict: " + facts["conflict_detail"])}.get(facts["eligibility"], ("inconclusive", f"Policy evaluation is '{facts['eligibility']}'."))
    return result("policy", "Policy Interpretation Agent", f"{len(clauses)} clauses parsed; relevant: {', '.join(facts['relevant']) or 'none'}; eligibility: {facts['eligibility']}.",
                  F, checks, missing, stance[0], stance[1], facts)
