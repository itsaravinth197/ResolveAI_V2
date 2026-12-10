"""Mock adapters with fixed fictional fixtures. They never contact a network and say so in their mode."""
from __future__ import annotations
from .base import Adapter

# Fixtures mirror the five sample disputes so the demo can show both agreement and a discrepancy.
GATEWAY_FIXTURES = {
    "TXN-90311": dict(txn_id="TXN-90311", amount=45000.0, status="success", settlement_id="SET-5521", currency="INR"),
    "TXN-A1F90": dict(txn_id="TXN-A1F90", amount=18999.0, status="success", settlement_id="SET-9001", currency="INR"),
    "TXN-A1F91": dict(txn_id="TXN-A1F91", amount=18999.0, status="success", settlement_id="SET-9002", currency="INR"),
    "TXN-C77Q1": dict(txn_id="TXN-C77Q1", amount=7800.0, status="success", settlement_id="SET-7710", currency="INR"),
}
COURIER_FIXTURES = {
    "AWB-77120": dict(tracking_id="AWB-77120", status="delivered", delivered_at="2026-11-14T13:42:00", proof=dict(otp=False, signature=False, photo=False),
                      events=[("2026-11-11T10:15:00", "Dispatched"), ("2026-11-14T13:42:00", "Delivered")]),
    "AWB-81233": dict(tracking_id="AWB-81233", status="delivered", delivered_at="2026-11-21T15:30:00", proof=dict(otp=True, signature=False, photo=False),
                      events=[("2026-11-19T09:00:00", "Dispatched"), ("2026-11-21T15:30:00", "Delivered")]),
}


class MockGateway(Adapter):
    name, label, category = "mock_gateway", "Mock payment gateway", "payments"
    capabilities = ("lookup_payment",)
    docs = "Built-in fictional gateway data for the sample disputes. No network calls."

    def lookup_payment(self, txn_id):
        return GATEWAY_FIXTURES.get(txn_id)


class MockCourier(Adapter):
    name, label, category = "mock_courier", "Mock courier tracking", "logistics"
    capabilities = ("track",)
    docs = "Built-in fictional tracking data for the sample disputes. No network calls."

    def track(self, tracking_id):
        return COURIER_FIXTURES.get(tracking_id)
