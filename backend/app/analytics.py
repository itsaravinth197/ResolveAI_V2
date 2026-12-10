"""Operational analytics. Every number is computed from stored rows at request time; nothing is hard-coded.

Definitions (also returned in the payload so the UI can show them):
* time_to_decision_hours: case creation -> first human review that approved, rejected or modified.
* engine_ms: wall-clock time the agents took for real (non-simulated) investigation runs.
* requirement_coverage: satisfied ÷ total evidence requirements across each case's latest investigation.
* document_read_rate: uploaded documents whose text was extracted without warnings ÷ all uploaded documents.
"""
from __future__ import annotations
import json
from collections import Counter, defaultdict
from statistics import mean, median
from . import db
from .util import parse_dt

CATEGORY_LABEL = {"not_delivered": "Non-delivery", "duplicate_payment": "Duplicate payment", "not_dispatched": "Non-dispatch",
                  "damaged": "Damaged item", "refund_rejected": "Refund rejected", "unclassified": "Unclassified"}
STATUSES = ("new", "awaiting_evidence", "human_review", "ready_for_review", "resolved")
DEFINITIONS = {
    "time_to_decision_hours": "Hours from case creation to the first human approve/reject/modify decision.",
    "engine_ms": "Agent execution time for real (non-simulated) investigation runs.",
    "requirement_coverage": "Satisfied evidence requirements ÷ total requirements, over each case's latest investigation.",
    "document_read_rate": "Uploaded documents read without warnings ÷ all uploaded documents.",
    "unresolved_contradictions": "Unresolved contradictions in each case's latest real investigation.",
}


def _where(user, date_from, date_to, status, category, include_demo):
    from .auth import accessible_case_filter
    clauses, args = [], []
    if user:
        w, a = accessible_case_filter(user); clauses.append(w); args += a
    if date_from: clauses.append("created_at >= ?"); args.append(date_from)
    if date_to: clauses.append("created_at < ?"); args.append(date_to + "T99")  # inclusive of the whole end day
    if status:
        if status not in STATUSES: raise ValueError(f"Unknown status '{status}'.")
        clauses.append("status = ?"); args.append(status)
    if category: clauses.append("category = ?"); args.append(category)
    if not include_demo: clauses.append("COALESCE(is_demo,0) = 0")
    return " AND ".join(clauses) or "1=1", tuple(args)


def _q(values, unit=""):
    if not values:
        return dict(count=0, mean=None, median=None, unit=unit)
    return dict(count=len(values), mean=round(mean(values), 2), median=round(median(values), 2), unit=unit)


def compute(user=None, date_from="", date_to="", status="", category="", include_demo=True) -> dict:
    where, args = _where(user, date_from, date_to, status, category, include_demo)
    cases = db.rows(f"SELECT id,created_at,status,category,review_status,owner_id,assignee_id,is_demo,data FROM cases WHERE {where}", args)
    ids = [c["id"] for c in cases]
    marks = ",".join("?" * len(ids)) or "''"
    invs = db.rows(f"SELECT id,case_id,created_at,simulated,outcome,sufficiency,result FROM investigations WHERE case_id IN ({marks}) ORDER BY created_at, rowid", tuple(ids))
    docs = db.rows(f"SELECT case_id,kind,warnings,text FROM documents WHERE case_id IN ({marks})", tuple(ids))
    reviews = db.rows(f"SELECT case_id,ts,payload FROM audit_events WHERE event_type='HUMAN_REVIEW' AND case_id IN ({marks}) ORDER BY seq", tuple(ids))
    users = {u["id"]: u["name"] for u in db.rows("SELECT id,name FROM users")}

    latest, engine_ms, agent_runs = {}, [], defaultdict(lambda: dict(runs=0, reused=0, durations=[], stances=Counter(), findings=0))
    sims = 0
    for r in invs:
        if r["simulated"]:
            sims += 1
            continue
        res = json.loads(r["result"])
        latest[r["case_id"]] = res
        engine_ms.append(res.get("engine", {}).get("total_ms", 0))
        for name, o in res.get("agents", {}).items():
            a = agent_runs[name]
            if o.get("reused"):
                a["reused"] += 1
                continue
            a["runs"] += 1; a["durations"].append(o.get("duration_ms", 0)); a["stances"][o.get("stance")] += 1; a["findings"] += len(o.get("findings", []))

    created = {c["id"]: parse_dt(c["created_at"]) for c in cases}
    decided = {}
    for e in reviews:
        p = json.loads(e["payload"])
        if p.get("action") in ("approve", "reject", "modify") and e["case_id"] not in decided:
            decided[e["case_id"]] = parse_dt(e["ts"])
    ttd = [(decided[c] - created[c]).total_seconds() / 3600 for c in decided if created.get(c) and decided[c]]

    req_total = req_ok = unresolved = 0
    for res in latest.values():
        reqs = res["recommendation"]["sufficiency"]["requirements"]
        req_total += len(reqs); req_ok += sum(1 for q in reqs if q["satisfied"])
        unresolved += sum(1 for c in res.get("contradictions", []) if c["resolution"] == "unresolved")
    read_ok = sum(1 for d in docs if (d["text"] or "").strip() and json.loads(d["warnings"] or "[]") == [])

    by_status = Counter(c["status"] for c in cases)
    monthly = defaultdict(lambda: dict(opened=0, decided=0))
    for c in cases:
        monthly[c["created_at"][:7]]["opened"] += 1
    for cid, ts in decided.items():
        if ts: monthly[ts.strftime("%Y-%m")]["decided"] += 1
    workload = Counter()
    for c in cases:
        if c["status"] != "resolved":
            workload[c["assignee_id"] or c["owner_id"] or "unassigned"] += 1
    sources = Counter()
    for c in cases:
        for e in json.loads(c["data"]).get("evidence", []):
            sources[(e.get("source") or "unspecified").split(" ")[0].lower()] += 1
    for d in docs:
        sources["document:" + d["kind"]] += 1
    buckets = Counter()
    for h in ttd:
        buckets["< 1 h" if h < 1 else "1–24 h" if h < 24 else "1–7 days" if h < 168 else "> 7 days"] += 1

    return dict(
        filters=dict(date_from=date_from, date_to=date_to, status=status, category=category, include_demo=include_demo),
        totals=dict(total=len(cases), open=len(cases) - by_status["resolved"], resolved=by_status["resolved"],
                    awaiting_evidence=by_status["awaiting_evidence"], human_review=by_status["human_review"],
                    ready_for_review=by_status["ready_for_review"], not_investigated=by_status["new"],
                    amount_in_dispute=round(sum(float(json.loads(c["data"])["order"]["amount"] or 0) for c in cases if c["status"] != "resolved"), 2),
                    unresolved_contradictions=unresolved, simulations=sims),
        time_to_decision_hours=_q(ttd, "hours"), engine_ms=_q(engine_ms, "ms"),
        requirement_coverage=dict(satisfied=req_ok, total=req_total, rate=round(req_ok / req_total, 3) if req_total else None),
        document_read_rate=dict(read=read_ok, total=len(docs), rate=round(read_ok / len(docs), 3) if docs else None),
        by_status=[dict(status=s, count=by_status[s]) for s in STATUSES],
        categories=[dict(key=k, label=CATEGORY_LABEL.get(k, k), count=v) for k, v in Counter(c["category"] for c in cases).most_common()],
        outcomes=[dict(outcome=k, count=v) for k, v in Counter(r["recommendation"]["outcome"] for r in latest.values()).most_common()],
        monthly=[dict(month=m, **v) for m, v in sorted(monthly.items())],
        decision_time_distribution=[dict(bucket=b, count=buckets[b]) for b in ("< 1 h", "1–24 h", "1–7 days", "> 7 days")],
        evidence_sources=[dict(source=k, count=v) for k, v in sources.most_common(12)],
        workload=[dict(user_id=k, name=users.get(k, "Unassigned" if k == "unassigned" else k), open_cases=v) for k, v in workload.most_common()],
        agents=[dict(agent=n, runs=a["runs"], reused=a["reused"], avg_ms=round(mean(a["durations"]), 3) if a["durations"] else None,
                     findings_per_run=round(a["findings"] / a["runs"], 2) if a["runs"] else None, stances=dict(a["stances"]))
                for n, a in sorted(agent_runs.items())],
        definitions=DEFINITIONS)
