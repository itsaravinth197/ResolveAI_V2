"""Analytics, explainability, graph, saved scenarios, integrations and webhook ingestion (service layer)."""
import json, time, pytest
from helpers import fresh_db, sample_case
from app import analytics, auth, coordinator, db, service, webhooks
from app import integrations as integ
from app.integrations.base import IntegrationError, with_retry
from app.security import sign_webhook, AuthError
from app.whatif import build_items


def _load(sid, owner=None, investigate=True, demo=False):
    c, _ = sample_case(sid)
    v = service.create_case(c, owner_id=owner, is_demo=demo)
    return service.run_investigation(v["id"]) if investigate else v


def test_explainability_present_for_every_agent():
    c, _ = sample_case("S1")
    r = coordinator.investigate(c, [])
    ex = r["explainability"]
    assert set(ex) == {"payment", "fulfilment", "policy", "consistency", "coordinator"}
    for name in ("payment", "fulfilment", "policy", "consistency"):
        assert ex[name]["rules_applied"] or name == "consistency"
        assert ex[name]["confidence"] in ("low", "medium", "high") and "not a probability" in ex[name]["confidence_basis"]
        assert ex[name]["human_review_required"] is True
    assert ex["fulfilment"]["confidence"] == "low" and any(m["code"] == "delivery_otp" for m in ex["fulfilment"]["missing"])
    assert ex["coordinator"]["unresolved_questions"]


def test_graph_contains_parties_and_real_relationships():
    c, _ = sample_case("S2")
    g = coordinator.investigate(c, [])["graph"]
    ids = {n["id"] for n in g["nodes"]}
    assert {"CUSTOMER", "SELLER", "ORDER:ORD-31102", "PAY:TXN-A1F90", "PAY:TXN-A1F91", "REC"} <= ids
    rel = {(e["source"], e["relation"], e["target"]) for e in g["edges"]}
    assert ("CUSTOMER", "placed", "ORDER:ORD-31102") in rel and ("ORDER:ORD-31102", "paid_by", "PAY:TXN-A1F91") in rel
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])   # no dangling decorative edges


def test_analytics_from_stored_data_with_filters():
    fresh_db()
    a = auth.create_user("a@x.test", "A", "Password-123", "admin")
    i = auth.create_user("i@x.test", "I", "Password-123", "investigator")
    empty = analytics.compute(a)
    assert empty["totals"]["total"] == 0 and empty["time_to_decision_hours"]["mean"] is None
    v1 = _load("S1", owner=i["id"]); v2 = _load("S2", owner=a["id"]); _load("S3", owner=a["id"], investigate=False, demo=True)
    service.review(v2["id"], "approve", "A (admin)", "ok")
    m = analytics.compute(a)
    t = m["totals"]
    assert t["total"] == 3 and t["resolved"] == 1 and t["awaiting_evidence"] == 1 and t["not_investigated"] == 1 and t["open"] == 2
    assert m["time_to_decision_hours"]["count"] == 1 and m["engine_ms"]["count"] == 2
    assert t["unresolved_contradictions"] == sum(1 for x in service.get_case(v1["id"])["investigation"]["contradictions"] if x["resolution"] == "unresolved") + \
        sum(1 for x in service.get_case(v2["id"])["investigation"]["contradictions"] if x["resolution"] == "unresolved")
    assert {x["agent"] for x in m["agents"]} == {"payment", "fulfilment", "policy", "consistency"}
    assert analytics.compute(a, status="resolved")["totals"]["total"] == 1
    assert analytics.compute(a, category="duplicate_payment")["totals"]["total"] == 1
    assert analytics.compute(a, include_demo=False)["totals"]["total"] == 2
    assert analytics.compute(a, date_from="2999-01-01")["totals"]["total"] == 0
    assert analytics.compute(i)["totals"]["total"] == 1                       # investigator sees only own cases
    with pytest.raises(ValueError): analytics.compute(a, status="bogus")


def test_saved_scenarios_compare_and_isolation():
    fresh_db()
    v = _load("S1")
    cid = v["id"]
    before = json.dumps(service.load_case(cid), sort_keys=True)
    s1 = service.simulate(cid, build_items([dict(template="otp")], 45000), name="Courier finds OTP")
    s2 = service.simulate(cid, build_items([dict(template="other_address")], 45000), name="Wrong address")
    assert json.dumps(service.load_case(cid), sort_keys=True) == before         # real case untouched
    sims = service.list_simulations(cid)
    assert [x["label"] for x in sims] == ["Courier finds OTP", "Wrong address"]
    cmp = service.compare_simulations(cid, [s1["simulation_id"], s2["simulation_id"]])
    outs = [c["outcome"] for c in cmp["columns"]]
    assert outs == ["INSUFFICIENT_EVIDENCE", "CLAIM_NOT_SUPPORTED", "REFUND_RECOMMENDED"]
    assert cmp["columns"][0]["simulated"] is False and all(c["simulated"] for c in cmp["columns"][1:])
    assert all(c["outcome_changed"] for c in cmp["columns"][1:])
    assert service.get_case(cid)["investigation"]["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"
    assert db.verify_chain(cid)["valid"]
    db.execute("UPDATE investigations SET result=replace(result,'REFUND_RECOMMENDED','CLAIM_NOT_SUPPORTED') WHERE id=?", (s2["simulation_id"],))
    assert not db.verify_chain(cid)["valid"]                                     # simulation tampering detected
    with pytest.raises(ValueError): service.compare_simulations(cid, [])


def test_retry_backoff():
    calls, sleeps = [], []
    def flaky():
        calls.append(1)
        if len(calls) < 3: raise IntegrationError("503", retryable=True)
        return "ok"
    assert with_retry(flaky, sleep=sleeps.append) == ("ok", 3) and sleeps == [0.25, 0.5]
    with pytest.raises(IntegrationError): with_retry(lambda: (_ for _ in ()).throw(IntegrationError("400", retryable=False)), sleep=sleeps.append)


def test_mock_integrations_compare_without_modifying_case():
    fresh_db()
    v = _load("S1"); cid = v["id"]
    before = json.dumps(service.load_case(cid), sort_keys=True)
    r = integ.verify_case_payments("mock_gateway", cid, service.load_case(cid))
    assert r["mock"] and r["matches"] == 1 and r["mismatches"] == 0
    t = integ.check_tracking("mock_courier", cid, service.load_case(cid))
    assert t["result"] == "match" and t["mock"]
    assert json.dumps(service.load_case(cid), sort_keys=True) == before
    assert {l["operation"] for l in integ.logs()} == {"verify_payments", "track"}
    assert any(e["event_type"] == "INTEGRATION_CHECK" for e in db.audit_events(cid))


def test_mock_reports_discrepancy_and_disabled_or_unconfigured_refuse(monkeypatch):
    fresh_db()
    c, _ = sample_case("S1"); c["payments"][0]["amount"] = 40000
    cid = service.create_case(c)["id"]
    r = integ.verify_case_payments("mock_gateway", cid, service.load_case(cid))
    assert r["mismatches"] == 1 and "amount" in r["rows"][0]["differences"][0]
    integ.set_enabled("mock_gateway", False, "admin")
    with pytest.raises(ValueError): integ.verify_case_payments("mock_gateway", cid, service.load_case(cid))
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    integ.set_enabled("stripe", True, "admin")
    with pytest.raises(ValueError, match="not configured"): integ.verify_case_payments("stripe", cid, service.load_case(cid))
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_abc")
    st = next(s for s in integ.status_all() if s["name"] == "stripe")
    assert st["mode"] == "not_configured" and st["config"]["live_key_refused"] and not st["tested_in_development"]


def test_webhook_ingestion_signed(monkeypatch):
    fresh_db()
    monkeypatch.setenv("RESOLVEAI_WEBHOOK_SECRET", "hook")
    cid = _load("S1")["id"]
    body = json.dumps(dict(case_id=cid, source="courier", evidence=dict(type="delivery_otp", description="OTP 4411 entered", data={}))).encode()
    ts = str(int(time.time()))
    with pytest.raises(AuthError): webhooks.ingest(body, ts, "sha256=bad")
    r = webhooks.ingest(body, ts, sign_webhook("hook", ts, body))
    assert r["accepted"] and service.get_case(cid)["investigation"]["recommendation"]["outcome"] == "CLAIM_NOT_SUPPORTED"
    ev = service.load_case(cid)["evidence"][-1]
    assert ev["source"] == "courier (webhook)" and ev["simulated"] is False
    bad = json.dumps(dict(case_id=cid, evidence=dict(type="anything"))).encode()
    with pytest.raises(ValueError): webhooks.ingest(bad, ts, sign_webhook("hook", ts, bad))
    monkeypatch.delenv("RESOLVEAI_WEBHOOK_SECRET")
    with pytest.raises(RuntimeError): webhooks.ingest(body, ts, sign_webhook("hook", ts, body))


def test_migrations_idempotent():
    fresh_db()
    v = db.schema_version()
    db.init_db(); db.init_db()
    assert db.schema_version() == v == len(db.MIGRATIONS)


def test_pdf_report_includes_new_sections():
    fresh_db()
    from app import report
    v = _load("S1"); cid = v["id"]
    service.add_document(cid, "inv.txt", "Invoice ORD-99999 ₹1".encode(), "invoice")
    cv = service.get_case(cid)
    pdf = report.build_pdf(cv, service.docs_for(cid, with_text=False), db.audit_events(cid), db.verify_chain(cid), [])
    assert pdf[:4] == b"%PDF" and len(pdf) > 5000
