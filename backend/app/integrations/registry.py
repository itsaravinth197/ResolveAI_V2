"""Registry and the two operations the workspace exposes: verify payments, check tracking.

Results are compared with the stored case record and reported. They are never written into the case evidence
automatically: a person decides whether to add anything, so a provider error cannot silently change an outcome."""
from __future__ import annotations
import json, os
from .. import db
from ..util import now_iso
from .base import IntegrationError, with_retry, log
from .mock import MockGateway, MockCourier
from .sandbox import StripeSandbox, RazorpaySandbox

ADAPTERS = {a.name: a for a in (MockGateway(), MockCourier(), StripeSandbox(), RazorpaySandbox())}
WEBHOOK = dict(name="webhook", label="Signed evidence webhook", category="ingestion",
               docs="POST /api/webhooks/evidence with an HMAC-SHA256 signature. Requires RESOLVEAI_WEBHOOK_SECRET.")


def get(name):
    if name not in ADAPTERS:
        raise ValueError(f"Unknown integration '{name}'.")
    return ADAPTERS[name]


def _enabled(name):
    r = db.one("SELECT enabled FROM integration_settings WHERE name=?", (name,))
    return bool(r["enabled"]) if r else name.startswith("mock_")   # mocks on by default, sandboxes off until enabled


def set_enabled(name, enabled, actor):
    get(name)
    db.execute("INSERT INTO integration_settings(name,enabled,updated_at,updated_by) VALUES(?,?,?,?) "
               "ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled, updated_at=excluded.updated_at, updated_by=excluded.updated_by",
               (name, 1 if enabled else 0, now_iso(), actor))
    return next(s for s in status_all() if s["name"] == name)


def status_all():
    out = []
    for a in ADAPTERS.values():
        last = db.one("SELECT ts,status,message FROM integration_logs WHERE integration=? ORDER BY id DESC LIMIT 1", (a.name,))
        mode = a.mode()
        out.append(dict(name=a.name, label=a.label, category=a.category, mode=mode, enabled=_enabled(a.name),
                        connected=_enabled(a.name) and mode in ("mock", "sandbox"), capabilities=list(a.capabilities),
                        config=a.config_status(), docs=a.docs, last_sync=last,
                        tested_in_development=a.name.startswith("mock_")))  # sandbox adapters were not exercised against real providers
    wh = bool(os.getenv("RESOLVEAI_WEBHOOK_SECRET"))
    out.append(dict(WEBHOOK, mode="configured" if wh else "not_configured", enabled=wh, connected=wh, capabilities=["ingest_evidence"],
                    config=dict(secret_present=wh), last_sync=db.one("SELECT ts,status,message FROM integration_logs WHERE integration='webhook' ORDER BY id DESC LIMIT 1"),
                    tested_in_development=True))
    return out


def _ready(a):
    if not _enabled(a.name):
        raise ValueError(f"{a.label} is disabled. An admin can enable it in Integration settings.")
    if a.mode() not in ("mock", "sandbox"):
        raise ValueError(f"{a.label} is not configured. {a.docs}")


def verify_case_payments(name, case_id, case, sleep=None):
    a = get(name); _ready(a)
    if "lookup_payment" not in a.capabilities:
        raise ValueError(f"{a.label} cannot look up payments.")
    rows, attempts_total, errors = [], 0, 0
    for p in case.get("payments", []):
        try:
            kw = dict(sleep=sleep) if sleep else {}
            remote, n = with_retry(lambda: a.lookup_payment(p["txn_id"]), **kw)
            attempts_total += n
        except IntegrationError as ex:
            errors += 1; attempts_total += getattr(ex, "attempts", 1)
            rows.append(dict(txn_id=p["txn_id"], result="error", message=str(ex)))
            continue
        if remote is None:
            rows.append(dict(txn_id=p["txn_id"], result="not_found", message="The provider has no record with this id."))
            continue
        diffs = []
        if abs(float(remote.get("amount") or 0) - float(p.get("amount") or 0)) > 0.01:
            diffs.append(f"amount: case {p.get('amount')} vs provider {remote.get('amount')}")
        if str(remote.get("status")) != str(p.get("status")):
            diffs.append(f"status: case {p.get('status')} vs provider {remote.get('status')}")
        if p.get("settlement_id") and remote.get("settlement_id") and remote["settlement_id"] != p["settlement_id"]:
            diffs.append(f"settlement: case {p['settlement_id']} vs provider {remote['settlement_id']}")
        rows.append(dict(txn_id=p["txn_id"], result="mismatch" if diffs else "match", differences=diffs, provider_record=remote))
    status = "error" if errors and errors == len(rows) else "partial" if errors else "ok"
    summary = dict(integration=name, mode=a.mode(), checked=len(rows), matches=sum(r["result"] == "match" for r in rows),
                   mismatches=sum(r["result"] == "mismatch" for r in rows), not_found=sum(r["result"] == "not_found" for r in rows), errors=errors)
    log(name, a.mode(), case_id, "verify_payments", status, attempts_total, json.dumps(summary), dict(rows=rows))
    db.audit(case_id, "Integration", "INTEGRATION_CHECK", dict(summary, operation="verify_payments",
             note="Read-only comparison. Case evidence was not modified." + (" MOCK DATA — not a real provider." if a.mode() == "mock" else "")))
    return dict(summary, rows=rows, mock=a.mode() == "mock")


def check_tracking(name, case_id, case):
    a = get(name); _ready(a)
    if "track" not in a.capabilities:
        raise ValueError(f"{a.label} cannot track shipments.")
    d = case.get("delivery") or {}
    tid = d.get("tracking_id")
    if not tid:
        raise ValueError("This case has no tracking number.")
    try:
        remote, n = with_retry(lambda: a.track(tid))
    except IntegrationError as ex:
        log(name, a.mode(), case_id, "track", "error", getattr(ex, "attempts", 1), str(ex)); raise ValueError(str(ex))
    if remote is None:
        res = dict(result="not_found", message="The provider has no shipment with this tracking number.")
    else:
        diffs = []
        if remote.get("status") != d.get("status"): diffs.append(f"status: case {d.get('status')} vs provider {remote.get('status')}")
        if (remote.get("delivered_at") or "") != (d.get("delivered_at") or ""): diffs.append(f"delivered_at: case {d.get('delivered_at')} vs provider {remote.get('delivered_at')}")
        proof = remote.get("proof") or {}
        for k, case_key in (("otp", "otp_verified"), ("signature", "signature"), ("photo", "photo")):
            if k in proof and d.get(case_key) is not None and bool(proof[k]) != bool(d.get(case_key)):
                diffs.append(f"{k} proof: case {d.get(case_key)} vs provider {proof[k]}")
        res = dict(result="mismatch" if diffs else "match", differences=diffs, provider_record=remote)
    res.update(integration=name, mode=a.mode(), tracking_id=tid, mock=a.mode() == "mock")
    log(name, a.mode(), case_id, "track", "ok", n, res["result"], res)
    db.audit(case_id, "Integration", "INTEGRATION_CHECK", dict(integration=name, mode=a.mode(), operation="track", result=res["result"],
             note="Read-only comparison. Case evidence was not modified." + (" MOCK DATA — not a real provider." if a.mode() == "mock" else "")))
    return res


def logs(limit=100, integration=None):
    if integration:
        r = db.rows("SELECT * FROM integration_logs WHERE integration=? ORDER BY id DESC LIMIT ?", (integration, limit))
    else:
        r = db.rows("SELECT * FROM integration_logs ORDER BY id DESC LIMIT ?", (limit,))
    for x in r:
        x["detail"] = json.loads(x["detail"] or "{}")
    return r
