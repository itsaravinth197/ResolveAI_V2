"""Signed webhook ingestion of evidence from external systems (courier, gateway, helpdesk).

Request:  POST /api/webhooks/evidence
Headers:  X-ResolveAI-Timestamp: <unix seconds>
          X-ResolveAI-Signature: sha256=<hex HMAC-SHA256(secret, timestamp + "." + raw body)>
Body:     {"case_id": "...", "source": "courier", "evidence": {"type": "...", "description": "...", "data": {...}}}

The timestamp window (5 minutes) limits replay; the signature proves the sender holds the shared secret.
It does not prove the evidence is true, which is why the item is recorded with its source and audited."""
from __future__ import annotations
import json, os
from . import service
from .integrations.base import log
from .security import verify_webhook, AuthError

ALLOWED_TYPES = {"delivery_otp", "recipient_signature", "delivery_photo", "courier_report", "seller_dispatch_proof", "gateway_confirmation",
                 "settlement_report", "gateway_reversal", "duplicate_settlement", "bank_statement", "courier_condition_note"}
MAX_BODY = 64 * 1024


def ingest(raw: bytes, timestamp: str, signature: str) -> dict:
    secret = os.getenv("RESOLVEAI_WEBHOOK_SECRET", "")
    if not secret:
        raise RuntimeError("Webhook ingestion is not configured (RESOLVEAI_WEBHOOK_SECRET is unset).")
    if len(raw) > MAX_BODY:
        raise ValueError("Webhook body too large.")
    try:
        verify_webhook(secret, timestamp, raw, signature)
    except AuthError as ex:
        log("webhook", "configured", None, "ingest", "rejected", 1, str(ex))
        raise
    try:
        body = json.loads(raw)
        cid, ev, src = body["case_id"], body["evidence"], str(body.get("source") or "external")[:40]
        if not isinstance(ev, dict) or ev.get("type") not in ALLOWED_TYPES:
            raise ValueError(f"evidence.type must be one of: {', '.join(sorted(ALLOWED_TYPES))}")
        item = dict(type=ev["type"], description=str(ev.get("description", ""))[:500], source=f"{src} (webhook)",
                    data=ev.get("data") if isinstance(ev.get("data"), dict) else {})
    except (KeyError, TypeError, json.JSONDecodeError) as ex:
        log("webhook", "configured", None, "ingest", "rejected", 1, f"invalid payload: {ex}")
        raise ValueError("Invalid webhook payload: expected case_id, source and evidence{type, description, data}.")
    result = service.add_evidence(cid, item, actor=f"webhook:{src}")
    log("webhook", "configured", cid, "ingest", "ok", 1, f"{item['type']} from {src}")
    return dict(accepted=True, case_id=cid, evidence_type=item["type"], status=result["status"])
