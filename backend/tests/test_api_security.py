"""API-level authentication, authorisation and hardening tests (require FastAPI; run in CI)."""
import io, json, time
from conftest import DEMO_PW
from app.security import sign_webhook


def test_health_is_public_and_reports_schema(app_client):
    h = app_client.get("/api/health").json()
    assert h["status"] == "ok" and h["schema_version"] >= 3 and h["decision_engine"] == "rule-based"


def test_protected_routes_require_token(app_client):
    for m, url in (("get", "/api/cases"), ("get", "/api/dashboard"), ("get", "/api/analytics"), ("post", "/api/samples/S1/load"), ("get", "/api/integrations")):
        assert getattr(app_client, m)(url).status_code == 401
    assert app_client.get("/api/cases", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_security_headers(app_client):
    r = app_client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and r.headers["x-request-id"]


def test_login_failure_and_rate_limit(app_client):
    for _ in range(10):
        assert app_client.post("/api/auth/login", json=dict(email="ratelimit@x.test", password="wrong-pass-1")).status_code == 401
    r = app_client.post("/api/auth/login", json=dict(email="ratelimit@x.test", password="wrong-pass-1"))
    assert r.status_code == 429 and "retry-after" in r.headers


def test_me_and_logout(app_client):
    tok = app_client.post("/api/auth/login", json=dict(email="reviewer@resolveai.demo", password=DEMO_PW)).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    assert app_client.get("/api/auth/me", headers=h).json()["role"] == "reviewer"
    assert app_client.post("/api/auth/logout", headers=h).status_code == 204
    assert app_client.get("/api/auth/me", headers=h).status_code == 401


def test_role_enforcement(client, investigator, reviewer):
    cid = investigator.post("/api/samples/S1/load?investigate=true").json()["id"]
    assert reviewer.post("/api/samples/S2/load").status_code == 403                       # reviewers cannot create cases
    assert reviewer.post(f"/api/cases/{cid}/evidence", json=dict(type="delivery_otp")).status_code == 403
    assert investigator.post(f"/api/cases/{cid}/review", json=dict(action="approve")).status_code == 403
    r = reviewer.post(f"/api/cases/{cid}/review", json=dict(action="request_evidence", note="need OTP"))
    assert r.status_code == 200 and r.json()["case"]["review"]["reviewer"].startswith("Riya Reviewer")
    assert investigator.get("/api/users").status_code == 403 and client.get("/api/users").status_code == 200
    assert investigator.put("/api/integrations/stripe", json=dict(enabled=True)).status_code == 403


def test_case_level_isolation_returns_404(client, investigator):
    admin_case = client.post("/api/samples/S2/load").json()["id"]
    assert investigator.get(f"/api/cases/{admin_case}").status_code == 404                # not 403: existence not disclosed
    assert admin_case not in {c["id"] for c in investigator.get("/api/cases").json()}
    inv_id = investigator.get("/api/auth/me").json()["id"]
    assert client.post(f"/api/cases/{admin_case}/assign", json=dict(assignee_id=inv_id)).status_code == 200
    assert investigator.get(f"/api/cases/{admin_case}").status_code == 200


def test_client_cannot_inject_simulated_real_evidence(client):
    cid = client.post("/api/samples/S1/load?investigate=true").json()["id"]
    r = client.post(f"/api/cases/{cid}/evidence", json=dict(type="delivery_otp", simulated=True)).json()
    assert r["case"]["evidence"][-1]["simulated"] is False


def test_named_scenarios_and_compare(client):
    cid = client.post("/api/samples/S1/load?investigate=true").json()["id"]
    a = client.post(f"/api/cases/{cid}/whatif", json=dict(name="OTP appears", selections=[dict(template="otp")])).json()
    b = client.post(f"/api/cases/{cid}/whatif", json=dict(name="Parcel lost", selections=[dict(template="lost")])).json()
    sims = client.get(f"/api/cases/{cid}/simulations").json()
    assert [s["label"] for s in sims] == ["OTP appears", "Parcel lost"]
    cmp = client.post(f"/api/cases/{cid}/simulations/compare", json=dict(simulation_ids=[a["simulation_id"], b["simulation_id"]])).json()
    assert len(cmp["columns"]) == 3 and cmp["columns"][0]["simulated"] is False


def test_analytics_endpoint(client):
    client.post("/api/samples/S3/load?investigate=true")
    a = client.get("/api/analytics?include_demo=true").json()
    assert a["totals"]["total"] >= 1 and a["definitions"]
    assert client.get("/api/analytics?status=bogus").status_code == 400


def test_integrations_and_webhook(client, app_client):
    cid = client.post("/api/samples/S1/load?investigate=true").json()["id"]
    st = {s["name"]: s for s in client.get("/api/integrations").json()}
    assert st["mock_gateway"]["mode"] == "mock" and st["stripe"]["mode"] == "not_configured"
    r = client.post(f"/api/cases/{cid}/integrations/mock_gateway/verify-payments").json()
    assert r["mock"] and r["matches"] == 1
    body = json.dumps(dict(case_id=cid, source="courier", evidence=dict(type="delivery_otp", description="OTP"))).encode()
    ts = str(int(time.time()))
    assert app_client.post("/api/webhooks/evidence", content=body, headers={"X-ResolveAI-Timestamp": ts, "X-ResolveAI-Signature": "sha256=00"}).status_code == 401
    ok = app_client.post("/api/webhooks/evidence", content=body, headers={"X-ResolveAI-Timestamp": ts, "X-ResolveAI-Signature": sign_webhook("test-webhook-secret", ts, body)})
    assert ok.status_code == 202 and ok.json()["accepted"]


def test_document_download_is_attachment(client):
    cid = client.post("/api/samples/S1/load").json()["id"]
    d = client.post(f"/api/cases/{cid}/documents", data=dict(kind="other"), files=dict(file=("n.txt", io.BytesIO(b"<script>alert(1)</script>"), "text/plain"))).json()["documents"][-1]
    r = client.get(f"/api/cases/{cid}/documents/{d['id']}/file")
    assert r.status_code == 200 and r.headers["content-disposition"].startswith("attachment")
