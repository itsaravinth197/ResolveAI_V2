"""Shared structures for specialist agents."""
from __future__ import annotations

DOC_KIND_TO_EVIDENCE = {
    "customer_photo": "customer_photo", "seller_photo": "seller_pre_dispatch_photo", "courier_report": "courier_report",
    "bank_statement": "bank_statement", "delivery_proof": "delivery_photo", "dispatch_proof": "seller_dispatch_proof",
    "invoice": "invoice", "unboxing_video": "unboxing_video", "gateway_statement": "settlement_report",
}


def finding(fid, kind, title, detail, severity="low", refs=None, simulated=False):
    """kind: verified | concern | missing | info"""
    return {"id": fid, "kind": kind, "title": title, "detail": detail, "severity": severity,
            "refs": refs or [], "simulated": simulated}


def evidence_pool(case: dict, docs: list[dict]) -> list[dict]:
    items = list(case.get("evidence", []))
    for d in docs:
        et = DOC_KIND_TO_EVIDENCE.get(d.get("kind"))
        if et:
            items.append({"id": d["id"], "type": et, "description": d.get("filename", ""), "source": "uploaded document",
                          "data": (d.get("extracted") or {}).get("fields", {}), "simulated": False, "doc": True})
    return items


def of_type(pool: list[dict], *types: str) -> list[dict]:
    return [e for e in pool if e.get("type") in types]


def sim_flag(items: list[dict]) -> bool:
    return any(e.get("simulated") for e in items)


def result(agent, title, summary, findings, checks, missing, stance, stance_reason, facts):
    return {"agent": agent, "title": title, "summary": summary, "findings": findings, "checks": checks,
            "missing": missing, "stance": stance, "stance_reason": stance_reason, "facts": facts}
