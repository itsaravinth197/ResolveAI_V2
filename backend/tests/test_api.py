import io
from app import db

def load(client, sid="S1", investigate=True):
    r = client.post(f"/api/samples/{sid}/load?investigate={'true' if investigate else 'false'}"); assert r.status_code == 200, r.text; return r.json()

def test_health(client):
    assert client.get("/api/health").json()["decision_engine"] == "rule-based"

def test_full_flow_s1(client):
    c = load(client); cid = c["id"]
    assert c["investigation"]["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE" and c["status"] == "awaiting_evidence"
    sim = client.post(f"/api/cases/{cid}/whatif", json=dict(selections=[dict(template="otp")])).json()
    assert sim["diff"]["outcome_changed"] and sim["diff"]["after"]["outcome"] == "CLAIM_NOT_SUPPORTED"
    assert client.get(f"/api/cases/{cid}").json()["investigation"]["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"  # simulation did not leak
    assert all(not e.get("simulated") for e in client.get(f"/api/cases/{cid}").json()["case"]["evidence"])
    r = client.post(f"/api/cases/{cid}/evidence", json=dict(type="delivery_otp", source="courier", description="OTP log", data={})).json()
    assert r["investigation"]["recommendation"]["outcome"] == "CLAIM_NOT_SUPPORTED"
    a = client.get(f"/api/cases/{cid}/audit").json(); types = [e["event_type"] for e in a["events"]]
    assert a["verification"]["valid"] and {"CASE_CREATED", "INVESTIGATION_RUN", "SIMULATION_RUN", "EVIDENCE_SUBMITTED", "RECOMMENDATION_CHANGED"} <= set(types)
    rv = client.post(f"/api/cases/{cid}/review", json=dict(action="approve", reviewer="A. Reviewer", note="ok")).json()
    assert rv["review_status"] == "approved" and rv["status"] == "resolved"
    pdf = client.get(f"/api/cases/{cid}/report.pdf"); assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and len(pdf.content) > 5000

def test_audit_tamper_detection(client):
    cid = load(client, "S2")["id"]; assert client.get(f"/api/cases/{cid}/audit/verify").json()["valid"]
    db.execute("UPDATE audit_events SET payload=replace(payload,'S2','XX') WHERE case_id=? AND seq=1", (cid,))
    v = client.get(f"/api/cases/{cid}/audit/verify").json(); assert not v["valid"] and not v["details"][0]["ok"]

def test_investigation_tamper_detection(client):
    cid = load(client, "S3")["id"]
    db.execute("UPDATE investigations SET result=replace(result,'SELLER_ACTION_REQUIRED','REFUND_RECOMMENDED') WHERE case_id=?", (cid,))
    assert not client.get(f"/api/cases/{cid}/audit/verify").json()["valid"]

def test_upload_policy_and_files(client):
    cid = load(client, "S5", False)["id"]
    r = client.post(f"/api/cases/{cid}/documents", data=dict(kind="policy"), files=dict(file=("p.txt", io.BytesIO(b"3.1 Refund for defects within 10 days of delivery with photograph."), "text/plain")))
    assert r.status_code == 201 and r.json()["documents"][0]["sha256"]
    assert client.post(f"/api/cases/{cid}/documents", data=dict(kind="other"), files=dict(file=("x.exe", io.BytesIO(b"MZ"), "application/octet-stream"))).status_code == 400
    # content that does not match its extension is now rejected (v2: magic-byte validation)
    assert client.post(f"/api/cases/{cid}/documents", data=dict(kind="other"), files=dict(file=("broken.pdf", io.BytesIO(b"not a pdf"), "application/pdf"))).status_code == 400
    bad = client.post(f"/api/cases/{cid}/documents", data=dict(kind="other"), files=dict(file=("broken.pdf", io.BytesIO(b"%PDF-1.4 truncated"), "application/pdf")))
    assert bad.status_code == 201 and bad.json()["documents"][-1]["warnings"]       # malformed but genuine-looking PDF handled gracefully
    assert client.post(f"/api/cases/{cid}/documents", data=dict(kind="other"), files=dict(file=("e.txt", io.BytesIO(b""), "text/plain"))).status_code == 400

def test_document_order_mismatch_detected(client):
    cid = load(client, "S1")["id"]
    r = client.post(f"/api/cases/{cid}/documents", data=dict(kind="invoice"), files=dict(file=("inv.txt", io.BytesIO(b"Invoice for ORD-99999 amount Rs. 54,000 txn TXN-ZZZ999"), "text/plain"))).json()
    ids = {c["id"] for c in r["investigation"]["contradictions"]}
    assert any(i.startswith("X-ID-") for i in ids) and any(i.startswith("X-AMT-") for i in ids) and any(i.startswith("X-TX-") for i in ids)

def test_create_edit_validation(client):
    bad = client.post("/api/cases", json=dict(title="", order=dict(order_id="O1"), customer_claim="x")); assert bad.status_code == 422
    body = dict(title="Manual case", order=dict(order_id="ORD-1", amount=500), customer_claim="My parcel was never delivered", payments=[dict(txn_id="TXN-1", amount=500)])
    c = client.post("/api/cases", json=body).json(); assert c["primary_claim"] == "not_delivered"
    body["order"]["amount"] = 600; u = client.put(f"/api/cases/{c['id']}", json=body).json(); assert u["case"]["stale"] and u["case"]["order"]["amount"] == 600
    inv = client.post(f"/api/cases/{c['id']}/investigate").json(); assert inv["investigation"] and not inv["case"]["stale"]
    assert client.get("/api/cases/NOPE").status_code == 404
    assert client.delete(f"/api/cases/{c['id']}").status_code == 204

def test_dashboard_uses_real_data(client):
    for sid in ("S1", "S4"): load(client, sid)
    d = client.get("/api/dashboard").json()
    assert d["total_cases"] >= 2 and d["total_investigated"] >= 2 and sum(x["count"] for x in d["categories"]) == d["total_cases"]
    assert d["awaiting_evidence"] + d["human_review"] + d["ready_for_review"] + d["resolved"] <= d["total_cases"]

def test_review_requires_investigation(client):
    cid = load(client, "S2", False)["id"]
    assert client.post(f"/api/cases/{cid}/review", json=dict(action="approve", reviewer="x")).status_code == 400


def test_case_export_bundle(client):
    cid = load(client, "S1")["id"]
    r = client.get(f"/api/cases/{cid}/export.json")
    assert r.status_code == 200
    assert "attachment;" in r.headers["content-disposition"]
    body = r.json()
    assert body["format"] == "resolveai.case-export" and body["version"] == 2
    assert body["case"]["id"] == cid
    assert body["investigations"] and body["audit"]
    assert body["integrity"]["valid"] is True
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"


def test_audit_sequence_gap_is_detected(client):
    cid = load(client, "S3")["id"]
    client.post(f"/api/cases/{cid}/investigate")  # ensure there is an event after seq 2
    db.execute("DELETE FROM audit_events WHERE case_id=? AND seq=2", (cid,))
    result = client.get(f"/api/cases/{cid}/audit/verify").json()
    assert result["valid"] is False
    assert any("sequence gap" in problem for row in result["details"] for problem in row["problems"])


def test_upload_size_limit(client):
    cid = load(client, "S1", False)["id"]
    payload = b"x" * (10 * 1024 * 1024 + 1)
    r = client.post(f"/api/cases/{cid}/documents", data={"kind": "other"}, files={"file": ("large.txt", payload, "text/plain")})
    assert r.status_code == 413
