# Integrations

| Adapter | Mode | Needs | Verified during development |
|---|---|---|---|
| `mock_gateway` | mock | nothing | Yes (tests). Fixture data for the sample disputes only. |
| `mock_courier` | mock | nothing | Yes (tests). |
| `stripe` | sandbox | `STRIPE_SECRET_KEY=sk_test_…` | **No.** Written against Stripe's public REST docs (`GET /v1/payment_intents/{id}`); no credentials or network were available. |
| `razorpay` | sandbox | `RAZORPAY_KEY_ID=rzp_test_…`, `RAZORPAY_KEY_SECRET` | **No.** Same caveat (`GET /v1/payments/{id}`). |
| Signed evidence webhook | configured | `RESOLVEAI_WEBHOOK_SECRET` | Yes (tests). |

Not implemented: Shopify, Gmail complaint intake, courier tracking APIs. They would follow the adapter contract below.

## Behaviour

* Mock adapters are on by default; sandbox adapters are off until an admin enables them **and** test keys are set.
* Live keys are refused. Every result in the UI shows its mode; mock results carry "MOCK DATA — not a real provider".
* Checks compare provider data with the case record and report `match`, `mismatch`, `not_found` or `error`.
  **They never modify case evidence.** Each check is written to the sync log and the case audit trail.
* Retries: up to 3 attempts with exponential backoff (0.25 s, 0.5 s) on network errors and HTTP 429/5xx.

## Adapter contract

```python
class Adapter:
    name, label, category, capabilities, docs
    def mode(self) -> str: ...                  # "mock" | "sandbox" | "not_configured"
    def lookup_payment(self, txn_id) -> dict | None   # {txn_id, amount, status, settlement_id, currency}
    def track(self, tracking_id) -> dict | None       # {tracking_id, status, delivered_at, proof{otp,signature,photo}}
```
Register it in `integrations/registry.py`.

## Webhook

```
POST /api/webhooks/evidence
X-ResolveAI-Timestamp: 1765370000
X-ResolveAI-Signature: sha256=<hex HMAC-SHA256(secret, timestamp + "." + raw_body)>
{"case_id": "CASE-…", "source": "courier", "evidence": {"type": "delivery_otp", "description": "OTP 4411 entered", "data": {}}}
```
Accepted evidence types are listed in `webhooks.py`. A valid signature proves the sender holds the secret, not that the
evidence is true; the item is recorded with its source and re-runs the affected agents.
