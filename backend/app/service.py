"""Application services: case lifecycle, investigations, simulation, review, dashboard."""
from __future__ import annotations
import json, re, shutil
from pathlib import Path
from collections import Counter
from . import db, coordinator, llm
from .claims import detect_claims
from .documents import process_upload, KINDS
from .agents.base import DOC_KIND_TO_EVIDENCE
from .util import now_iso, new_id, sha256_text, sha256_bytes

ESCALATIONS = ("ESCALATE_CONFLICTING_EVIDENCE", "ESCALATE_POLICY_CONFLICT")


class NotFound(Exception):
    pass


def _case_row(case_id):
    r = db.one("SELECT * FROM cases WHERE id=?", (case_id,))
    if not r:
        raise NotFound(f"Case {case_id} not found")
    r["data"] = json.loads(r["data"])
    return r


def load_case(case_id):
    return _case_row(case_id)["data"]


def docs_for(case_id, with_text=True):
    out = []
    for d in db.rows("SELECT * FROM documents WHERE case_id=? ORDER BY uploaded_at", (case_id,)):
        d["extracted"] = json.loads(d["extracted"] or "{}"); d["warnings"] = json.loads(d["warnings"] or "[]")
        if not with_text: d.pop("text", None)
        d.pop("stored_path", None) if not with_text else None
        out.append(d)
    return out


def _save(case_id, data, status=None, review_status=None, category=None):
    r = _case_row(case_id)
    db.execute("UPDATE cases SET data=?, updated_at=?, title=?, status=?, review_status=?, category=? WHERE id=?",
               (json.dumps(data), now_iso(), data["title"], status or r["status"], review_status or r["review_status"], category or r["category"], case_id))


def _prepare(data: dict) -> dict:
    for i, e in enumerate(data.get("evidence", [])):
        e["id"] = e.get("id") or new_id("EV"); e["submitted_at"] = e.get("submitted_at") or now_iso(); e.setdefault("simulated", False)
    return data


def create_case(payload: dict, actor="Intake", source="manual", owner_id=None, is_demo=False) -> dict:
    data = _prepare(payload)
    data["review"] = dict(status="pending", reviewer="", note="", at="")
    data["stale"] = False
    cid = new_id("CASE"); t = now_iso()
    primary, _ = detect_claims(data["customer_claim"], data.get("category", "auto"))
    db.execute("INSERT INTO cases(id,created_at,updated_at,title,category,status,review_status,data,owner_id,is_demo) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (cid, t, t, data["title"], primary, "new", "pending", json.dumps(data), owner_id, 1 if is_demo else 0))
    db.audit(cid, actor, "CASE_CREATED", dict(source=source, title=data["title"], order_id=data["order"]["order_id"], amount=data["order"]["amount"],
                                               case_sha256=sha256_text(json.dumps(data, sort_keys=True))))
    for e in data.get("evidence", []):
        db.audit(cid, actor, "EVIDENCE_SUBMITTED", dict(evidence_id=e["id"], type=e["type"], source=e.get("source", ""), description=e.get("description", ""), via=source))
    return get_case(cid)


def update_case(cid, payload: dict, actor="Intake"):
    old = load_case(cid)
    new = _prepare(payload)
    new["review"], new["stale"] = old.get("review"), True
    changed = sorted(k for k in new if k not in ("review", "stale") and new[k] != old.get(k))
    primary, _ = detect_claims(new["customer_claim"], new.get("category", "auto"))
    _save(cid, new, category=primary)
    db.audit(cid, actor, "CASE_UPDATED", dict(changed_fields=changed, case_sha256=sha256_text(json.dumps(new, sort_keys=True))))
    for e in new.get("evidence", []):
        if e["id"] not in {x["id"] for x in old.get("evidence", [])}:
            db.audit(cid, actor, "EVIDENCE_SUBMITTED", dict(evidence_id=e["id"], type=e["type"], source=e.get("source", ""), description=e.get("description", ""), via="case edit"))
    return get_case(cid)


def delete_case(cid):
    _case_row(cid)
    for t in ("cases", "documents", "investigations", "audit_events"):
        db.execute(f"DELETE FROM {t} WHERE " + ("id" if t == "cases" else "case_id") + "=?", (cid,))
    # remove stored files too (previously left orphaned on disk)
    folder = (db.UPLOAD_DIR / cid).resolve()
    if folder.is_dir() and db.UPLOAD_DIR.resolve() in folder.parents:
        shutil.rmtree(folder, ignore_errors=True)


def latest_investigation(cid, simulated=False):
    r = db.one("SELECT * FROM investigations WHERE case_id=? AND simulated=? ORDER BY created_at DESC, rowid DESC LIMIT 1", (cid, 1 if simulated else 0))
    if r: r["result"] = json.loads(r["result"])
    return r


def _status_from(result, review_status):
    if review_status != "pending":
        return "resolved" if review_status in ("approved", "rejected", "modified") else "awaiting_evidence"
    rec = result["recommendation"]
    if rec["sufficiency"]["level"] == "Insufficient": return "awaiting_evidence"
    if rec["outcome"] in ESCALATIONS or any(c["resolution"] == "unresolved" for c in result["contradictions"]): return "human_review"
    return "ready_for_review"


def get_case(cid):
    r = _case_row(cid)
    inv = latest_investigation(cid)
    return dict(id=cid, created_at=r["created_at"], updated_at=r["updated_at"], status=r["status"], review_status=r["review_status"], primary_claim=r["category"],
                owner_id=r.get("owner_id"), assignee_id=r.get("assignee_id"), is_demo=bool(r.get("is_demo")),
                case=r["data"], documents=docs_for(cid, with_text=False), investigation=inv["result"] if inv else None, investigation_id=inv["id"] if inv else None,
                investigated_at=inv["created_at"] if inv else None)


def run_investigation(cid, trigger="manual", changed_types=None, actor="System"):
    r = _case_row(cid); case = r["data"]
    docs = docs_for(cid)
    prev_row = latest_investigation(cid)
    prev = prev_row["result"] if prev_row else None
    result = coordinator.investigate(case, docs, previous=prev, changed_types=changed_types)
    result["narrative"] = llm.narrate(result)
    inv_id = new_id("INV"); body = json.dumps(result, sort_keys=True, default=str)
    db.execute("INSERT INTO investigations(id,case_id,created_at,simulated,label,trigger,outcome,sufficiency,result) VALUES(?,?,?,?,?,?,?,?,?)",
               (inv_id, cid, now_iso(), 0, "", trigger, result["recommendation"]["outcome"], result["recommendation"]["sufficiency"]["level"], body))
    db.audit(cid, actor, "INVESTIGATION_RUN", dict(
        investigation_id=inv_id, trigger=trigger, rerun_for=changed_types, outcome=result["recommendation"]["outcome"], sufficiency=result["recommendation"]["sufficiency"]["level"],
        agents={n: dict(summary=o["summary"], stance=o["stance"], findings=[f["id"] for f in o["findings"]], reused=o.get("reused", False)) for n, o in result["agents"].items()},
        contradictions=[c["id"] for c in result["contradictions"]], evidence_requests=[q["code"] for q in result["evidence_requests"]], result_sha256=sha256_text(body), engine=result["engine"]))
    if prev and prev["recommendation"]["outcome"] != result["recommendation"]["outcome"]:
        db.audit(cid, actor, "RECOMMENDATION_CHANGED", dict(investigation_id=inv_id, before=prev["recommendation"]["outcome"], after=result["recommendation"]["outcome"], trigger=trigger))
    case["stale"] = False
    status = _status_from(result, r["review_status"])
    _save(cid, case, status=status)
    return get_case(cid)


def add_evidence(cid, item: dict, actor="Reviewer"):
    case = load_case(cid)
    item["id"] = item.get("id") or new_id("EV"); item["submitted_at"] = now_iso(); item["simulated"] = False
    case.setdefault("evidence", []).append(item)
    _save(cid, case)
    db.audit(cid, actor, "EVIDENCE_SUBMITTED", dict(evidence_id=item["id"], type=item["type"], source=item.get("source", ""), description=item.get("description", ""), data=item.get("data", {}), via="evidence form"))
    return run_investigation(cid, trigger=f"new evidence: {item['type']}", changed_types=[item["type"]], actor=actor) if latest_investigation(cid) else get_case(cid)


def add_document(cid, filename, data: bytes, kind: str, actor="Intake"):
    if kind not in KINDS: raise ValueError(f"Unknown document kind '{kind}'.")
    case = _case_row(cid)["data"]
    p = process_upload(filename, data)
    did = new_id("DOC"); safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:80]
    for f in p["extracted"].get("facts", []):
        f["source"]["document_id"] = did
    folder = db.UPLOAD_DIR / cid; folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{did}_{safe}"; path.write_bytes(data); digest = sha256_bytes(data)
    db.execute("INSERT INTO documents(id,case_id,filename,kind,mime,size,sha256,stored_path,text,extracted,warnings,uploaded_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (did, cid, filename, kind, p["mime"], len(data), digest, str(path), p["text"], json.dumps(p["extracted"]), json.dumps(p["warnings"]), now_iso()))
    db.audit(cid, actor, "DOCUMENT_UPLOADED", dict(document_id=did, filename=filename, kind=kind, size=len(data), sha256=digest, warnings=p["warnings"], extracted_fields={k: v for k, v in p["extracted"]["fields"].items() if v}))
    if latest_investigation(cid):
        et = "policy_document" if kind == "policy" else DOC_KIND_TO_EVIDENCE.get(kind)
        run_investigation(cid, trigger=f"document uploaded: {filename}", changed_types=[et] if et else ["policy_document", "customer_photo"], actor=actor)
    return get_case(cid)


def simulate(cid, items: list[dict], actor="Reviewer", name=""):
    case = load_case(cid)
    base_row = latest_investigation(cid)
    if not base_row:
        run_investigation(cid, trigger="baseline for simulation"); base_row = latest_investigation(cid)
    base = base_row["result"]
    sim_case = json.loads(json.dumps(case))
    for i, it in enumerate(items, 1):
        it = dict(it); it["id"] = f"SIM-{i}"; it["simulated"] = True; it["source"] = it.get("source") or "simulated"
        sim_case.setdefault("evidence", []).append(it)
    types = sorted({i["type"] for i in items})
    res = coordinator.investigate(sim_case, docs_for(cid), previous=base, changed_types=types)
    d = coordinator.diff(base, res)
    res["narrative"] = dict(text=d["explanation"], source="rule-based comparison", note="Hypothetical: not part of the case record.")
    res["simulated_items"] = items
    sid = new_id("SIM"); body = json.dumps(res, sort_keys=True, default=str)
    db.execute("INSERT INTO investigations(id,case_id,created_at,simulated,label,trigger,outcome,sufficiency,result) VALUES(?,?,?,?,?,?,?,?,?)",
               (sid, cid, now_iso(), 1, (name or "").strip()[:120] or ", ".join(types), "what-if", res["recommendation"]["outcome"], res["recommendation"]["sufficiency"]["level"], body))
    db.audit(cid, actor, "SIMULATION_RUN", dict(simulated=True, simulation_id=sid, scenario_name=(name or "").strip()[:120], result_sha256=sha256_text(body), hypothetical_evidence=[dict(type=i["type"], description=i.get("description", ""), data=i.get("data", {})) for i in items],
                                               before=d["before"]["outcome"], after=d["after"]["outcome"], outcome_changed=d["outcome_changed"],
                                               note="Hypothetical only. Did not modify the case, its evidence or its recommendation."))
    return dict(simulation_id=sid, base=base, result=res, diff=d, simulated_items=items)


def review(cid, action, reviewer, note):
    r = _case_row(cid); case = r["data"]
    inv = latest_investigation(cid)
    if not inv: raise ValueError("Run an investigation before recording a review.")
    st = {"approve": "approved", "reject": "rejected", "modify": "modified", "request_evidence": "pending"}[action]
    case["review"] = dict(status=st, action=action, reviewer=reviewer, note=note, at=now_iso(), investigation_id=inv["id"], outcome_at_review=inv["outcome"])
    status = _status_from(inv["result"], st) if action != "request_evidence" else "awaiting_evidence"
    _save(cid, case, status=status, review_status=st)
    db.audit(cid, reviewer, "HUMAN_REVIEW", dict(action=action, note=note, investigation_id=inv["id"], recommendation_at_review=inv["outcome"], sufficiency_at_review=inv["sufficiency"]))
    return get_case(cid)


def list_cases(user=None):
    from .auth import accessible_case_filter
    where, args = accessible_case_filter(user) if user else ("1=1", ())
    out = []
    for r in db.rows(f"SELECT id,title,category,status,review_status,updated_at,created_at,owner_id,assignee_id,is_demo,data FROM cases WHERE {where} ORDER BY updated_at DESC", args):
        d = json.loads(r.pop("data")); inv = latest_investigation(r["id"])
        r.update(amount=d["order"]["amount"], order_id=d["order"]["order_id"], customer=d["customer"]["name"], stale=d.get("stale", False),
                 outcome=inv["outcome"] if inv else None, sufficiency=inv["sufficiency"] if inv else None, investigated=bool(inv), headline=inv["result"]["recommendation"]["headline"] if inv else None)
        out.append(r)
    return out


def dashboard(user=None):
    cs = list_cases(user)
    inv = [c for c in cs if c["investigated"]]
    by = Counter(c["category"] for c in cs)
    LBL = {"not_delivered": "Non-delivery", "duplicate_payment": "Duplicate payment", "not_dispatched": "Non-dispatch", "damaged": "Damaged item", "refund_rejected": "Refund rejected", "unclassified": "Unclassified"}
    n = lambda s: sum(1 for c in cs if c["status"] == s)
    return dict(total_cases=len(cs), total_investigated=len(inv), awaiting_evidence=n("awaiting_evidence"), human_review=n("human_review"), ready_for_review=n("ready_for_review"), resolved=n("resolved"),
                amount_in_dispute=sum(c["amount"] for c in cs if c["status"] != "resolved"),
                categories=[dict(key=k, label=LBL.get(k, k), count=v) for k, v in by.most_common()],
                outcomes=[dict(outcome=k, count=v) for k, v in Counter(c["outcome"] for c in inv).most_common()], recent=cs[:8])


# ------------------------------------------------------------------ assignment
def assign_case(cid, assignee_id, actor="Admin"):
    _case_row(cid)
    if assignee_id:
        u = db.one("SELECT id, role, active FROM users WHERE id=?", (assignee_id,))
        if not u or not u["active"]:
            raise ValueError("Assignee not found or disabled.")
        if u["role"] not in ("investigator", "admin"):
            raise ValueError("Cases can only be assigned to investigators or admins.")
    db.execute("UPDATE cases SET assignee_id=?, updated_at=? WHERE id=?", (assignee_id or None, now_iso(), cid))
    db.audit(cid, actor, "CASE_ASSIGNED", dict(assignee_id=assignee_id or None))
    return get_case(cid)


# ------------------------------------------------------------------ saved scenarios
def list_simulations(cid):
    _case_row(cid)
    out = []
    for r in db.rows("SELECT id,created_at,label,outcome,sufficiency,result FROM investigations WHERE case_id=? AND simulated=1 ORDER BY created_at, rowid", (cid,)):
        res = json.loads(r.pop("result"))
        r["items"] = [dict(type=i.get("type"), description=i.get("description", "")) for i in res.get("simulated_items", [])]
        r["contradictions"] = len(res.get("contradictions", []))
        r["open_requests"] = len(res.get("evidence_requests", []))
        out.append(r)
    return out


def compare_simulations(cid, sim_ids: list[str]):
    """Side-by-side comparison of the real investigation and up to four saved scenarios."""
    if not 1 <= len(sim_ids) <= 4:
        raise ValueError("Choose between one and four saved scenarios to compare.")
    base_row = latest_investigation(cid)
    if not base_row:
        raise ValueError("Run an investigation first.")
    base = base_row["result"]
    cols = [dict(id=base_row["id"], label="Actual case (no hypothetical evidence)", simulated=False, **_summary(base))]
    for sid in sim_ids:
        r = db.one("SELECT id,label,result FROM investigations WHERE id=? AND case_id=? AND simulated=1", (sid, cid))
        if not r:
            raise NotFound(f"Scenario {sid} not found for this case")
        res = json.loads(r["result"])
        d = coordinator.diff(base, res)
        cols.append(dict(id=sid, label=r["label"], simulated=True, items=[i.get("description", i.get("type")) for i in res.get("simulated_items", [])],
                         outcome_changed=d["outcome_changed"], changes=d["changes"], explanation=d["explanation"], **_summary(res)))
    return dict(base_investigation_id=base_row["id"], columns=cols,
                note="Simulated columns are hypothetical. None of them changed the case record, its evidence or its recommendation.")


def _summary(res):
    rec = res["recommendation"]
    return dict(outcome=rec["outcome"], headline=rec["headline"], sufficiency=rec["sufficiency"]["level"], coverage=rec["sufficiency"]["coverage"],
                amount=rec.get("recommended_amount"), contradictions=len(res["contradictions"]),
                unresolved=sum(1 for c in res["contradictions"] if c["resolution"] == "unresolved"),
                requests=[q["title"] for q in res["evidence_requests"]],
                stances={n: o["stance"] for n, o in res["agents"].items()})
