import copy, pytest
from app.sample_data import SAMPLES
from app.schemas import CaseIn
from app import coordinator
from app.claims import detect_claims

def run(sample, extra=None):
    case = CaseIn(**copy.deepcopy(sample["case"])).model_dump()
    for i, e in enumerate(case["evidence"]): e["id"] = e["id"] or f"EV-{i}"
    for i, e in enumerate(extra or [], 1): case["evidence"].append(dict(id=f"SIM-{i}", simulated=True, source="sim", description="", **e))
    return coordinator.investigate(case, [])

S = {s["id"]: s for s in SAMPLES}

@pytest.mark.parametrize("s", SAMPLES, ids=[s["id"] for s in SAMPLES])
def test_expected_outcome(s):
    assert run(s)["recommendation"]["outcome"] == s["expected_outcome"]

def test_claim_classification():
    expect = {"S1": "not_delivered", "S2": "duplicate_payment", "S3": "not_dispatched", "S4": "damaged", "S5": "refund_rejected"}
    for sid, exp in expect.items():
        assert detect_claims(S[sid]["case"]["customer_claim"])[0] == exp

def test_s1_requests_exact_evidence_and_no_blame():
    r = run(S["S1"]); codes = {q["code"] for q in r["evidence_requests"]}
    assert {"delivery_otp", "recipient_signature", "delivery_photo", "courier_report"} <= codes
    assert all(q["why"] for q in r["evidence_requests"])
    assert r["recommendation"]["sufficiency"]["level"] == "Insufficient"
    assert r["recommendation"]["recommended_amount"] is None
    assert any(c["resolution"] == "unresolved" for c in r["contradictions"])

def test_s1_whatif_otp_changes_outcome():
    r = run(S["S1"], [dict(type="delivery_otp", data={})])
    assert r["recommendation"]["outcome"] == "CLAIM_NOT_SUPPORTED"
    assert "delivery_otp" not in {q["code"] for q in r["evidence_requests"]}

def test_s1_whatif_other_address_refund():
    r = run(S["S1"], [dict(type="courier_report", data=dict(finding="delivered_other_address", address="Plot 12, Sector 9, Noida 201301"))])
    assert r["recommendation"]["outcome"] == "REFUND_RECOMMENDED" and r["recommendation"]["recommended_amount"] == 45000

def test_s1_whatif_double_settlement_flags_duplicate():
    r = run(S["S1"], [dict(type="duplicate_settlement", data=dict(amount=45000, settlement_id="SET-X"))])
    assert r["agents"]["payment"]["facts"]["duplicate_candidate"] is True
    assert r["agents"]["payment"]["facts"]["duplicate_excess"] == 45000

def test_s2_excess_amount():
    r = run(S["S2"]); assert r["recommendation"]["recommended_amount"] == 18999
    assert any(c["id"] == "X-SPAY" for c in r["contradictions"])  # seller says one payment

def test_s2_reversal_whatif():
    assert run(S["S2"], [dict(type="gateway_reversal", data=dict(amount=18999))])["recommendation"]["outcome"] == "NO_ACTION_REVERSAL_FOUND"

def test_s2_same_settlement_not_called_duplicate():
    s = copy.deepcopy(S["S2"]); s["case"]["payments"][1]["settlement_id"] = "SET-9001"
    assert run(s)["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"

def test_s2_unconfirmed_second_payment():
    s = copy.deepcopy(S["S2"]); s["case"]["payments"][1]["gateway_confirmation"] = False
    r = run(s); assert r["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"
    assert "gateway_confirmation" in {q["code"] for q in r["evidence_requests"]}

def test_s3_dispatch_proof_changes_outcome():
    r = run(S["S3"]); assert "seller_dispatch_proof" in {q["code"] for q in r["evidence_requests"]}
    assert run(S["S3"], [dict(type="seller_dispatch_proof", data=dict(dispatched_at="2026-11-20T10:00:00"))])["recommendation"]["outcome"] == "CLAIM_NOT_SUPPORTED"

def test_s4_contradictions_and_resolution_path():
    r = run(S["S4"]); ids = {c["id"] for c in r["contradictions"]}
    assert {"X-COND", "X-SERIAL"} <= ids
    r2 = run(S["S4"], [dict(type="courier_condition_note", data=dict(condition="damaged")), dict(type="serial_verification", data=dict(match=True))])
    assert r2["recommendation"]["outcome"] == "REPLACEMENT_OR_REFUND_RECOMMENDED"
    r3 = run(S["S4"], [dict(type="serial_verification", data=dict(match=False))])
    assert any(c["id"] == "X-SERIALV" and c["resolution"] == "favours_seller" for c in r3["contradictions"])

def test_s5_policy_conflict_and_rulings():
    r = run(S["S5"]); assert r["agents"]["policy"]["facts"]["conflict"]
    assert r["recommendation"]["outcome"] == "ESCALATE_POLICY_CONFLICT"
    assert run(S["S5"], [dict(type="policy_ruling", data=dict(clause="2.4", applies=False))])["recommendation"]["outcome"] == "REJECTION_INCONSISTENT_WITH_POLICY"
    assert run(S["S5"], [dict(type="policy_ruling", data=dict(clause="2.1", applies=False))])["recommendation"]["outcome"] == "REJECTION_CONSISTENT_WITH_POLICY"

def test_no_policy_never_cites_clauses():
    s = copy.deepcopy(S["S5"]); s["case"]["policy_text"] = ""
    r = run(s); assert r["recommendation"]["policy_basis"] == [] and r["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"
    assert "policy_document" in {q["code"] for q in r["evidence_requests"]}

def test_policy_citations_are_verbatim():
    r = run(S["S5"]); pol = S["S5"]["case"]["policy_text"]
    for b in r["recommendation"]["policy_basis"]: assert b["text"] in " ".join(pol.split()) or b["text"] in pol

def test_missing_everything_does_not_crash():
    case = CaseIn(title="x", order=dict(order_id="ORD-1", amount=100), customer_claim="Something odd happened").model_dump()
    r = coordinator.investigate(case, []); assert r["recommendation"]["outcome"] == "INSUFFICIENT_EVIDENCE"

def test_simulated_flags_propagate():
    r = run(S["S1"], [dict(type="delivery_otp", data={})])
    assert r["simulated"] and any(f["simulated"] for f in r["agents"]["fulfilment"]["findings"])

def test_rerun_reuses_unaffected_agents():
    case = CaseIn(**copy.deepcopy(S["S1"]["case"])).model_dump(); base = coordinator.investigate(case, [])
    case["evidence"].append(dict(id="EV-9", type="delivery_otp", description="", source="courier", data={}, simulated=False))
    r = coordinator.investigate(case, [], previous=base, changed_types=["delivery_otp"])
    assert r["agents"]["payment"]["reused"] is True and r["agents"]["fulfilment"]["reused"] is False


def test_courier_answer_removes_moot_requests():
    r = run(S["S1"], [dict(type="courier_report", data=dict(finding="delivered_other_address", address="Plot 12, Sector 9, Noida 201301"))])
    assert r["evidence_requests"] == []

def test_s1_policy_incomplete_until_courier_investigation():
    r = run(S["S1"]); assert r["agents"]["policy"]["facts"]["eligibility"] == "incomplete"
    assert r["agents"]["policy"]["stance"] == "inconclusive"


def test_diff_reports_payment_changes_even_when_outcome_same():
    base = run(S["S1"]); new = run(S["S1"], [dict(type="duplicate_settlement", data=dict(amount=45000, settlement_id="SET-X"))])
    d = coordinator.diff(base, new)
    assert not d["outcome_changed"] and any("Payment agent" in c["text"] for c in d["changes"]) and any(c["kind"] == "secondary_issue" for c in d["changes"])
    assert "does not change any finding" not in d["explanation"]


def test_yet_to_be_shipped_is_non_dispatch():
    # regression: found by the benchmark (run 1); "yet to be shipped" previously classified as 'unclassified'
    for t in ("Paid weeks ago but the item is yet to be shipped.", "My order is yet to be dispatched."):
        assert detect_claims(t)[0] == "not_dispatched"
