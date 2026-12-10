"""Provider TEST-environment adapters. They run only with test credentials and refuse live keys.

These were written against the providers' public REST documentation. They have NOT been exercised against the
real sandboxes during development (no credentials and no network were available); see docs/INTEGRATIONS.md.
"""
from __future__ import annotations
import base64, json, os, urllib.error, urllib.parse, urllib.request
from .base import Adapter, IntegrationError

TIMEOUT = 10


def _get(url, headers):
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            return None
        raise IntegrationError(f"HTTP {ex.code} from provider", retryable=ex.code in (429, 500, 502, 503, 504))
    except (urllib.error.URLError, TimeoutError) as ex:
        raise IntegrationError(f"Network error: {ex}", retryable=True)


class StripeSandbox(Adapter):
    name, label, category = "stripe", "Stripe (test mode)", "payments"
    capabilities = ("lookup_payment",)
    docs = "Set STRIPE_SECRET_KEY to a test key (sk_test_…). Looks up PaymentIntents by id (pi_…)."

    def _key(self):
        return os.getenv("STRIPE_SECRET_KEY", "")

    def mode(self):
        k = self._key()
        return "sandbox" if k.startswith("sk_test_") else "not_configured"

    def config_status(self):
        k = self._key()
        return dict(key_present=bool(k), live_key_refused=k.startswith("sk_live_"))

    def lookup_payment(self, txn_id):
        if self.mode() != "sandbox":
            raise IntegrationError("Stripe is not configured with a test key.")
        if not txn_id.startswith("pi_"):
            return None  # not a Stripe PaymentIntent id
        d = _get("https://api.stripe.com/v1/payment_intents/" + urllib.parse.quote(txn_id), {"Authorization": "Bearer " + self._key()})
        if not d:
            return None
        return dict(txn_id=d["id"], amount=d.get("amount_received", d.get("amount", 0)) / 100, status="success" if d.get("status") == "succeeded" else d.get("status"),
                    settlement_id=d.get("latest_charge") or "", currency=(d.get("currency") or "").upper())


class RazorpaySandbox(Adapter):
    name, label, category = "razorpay", "Razorpay (test mode)", "payments"
    capabilities = ("lookup_payment",)
    docs = "Set RAZORPAY_KEY_ID (rzp_test_…) and RAZORPAY_KEY_SECRET. Looks up payments by id (pay_…)."

    def mode(self):
        kid = os.getenv("RAZORPAY_KEY_ID", "")
        return "sandbox" if kid.startswith("rzp_test_") and os.getenv("RAZORPAY_KEY_SECRET") else "not_configured"

    def config_status(self):
        kid = os.getenv("RAZORPAY_KEY_ID", "")
        return dict(key_present=bool(kid), secret_present=bool(os.getenv("RAZORPAY_KEY_SECRET")), live_key_refused=kid.startswith("rzp_live_"))

    def lookup_payment(self, txn_id):
        if self.mode() != "sandbox":
            raise IntegrationError("Razorpay is not configured with test keys.")
        if not txn_id.startswith("pay_"):
            return None
        auth = base64.b64encode(f"{os.environ['RAZORPAY_KEY_ID']}:{os.environ['RAZORPAY_KEY_SECRET']}".encode()).decode()
        d = _get("https://api.razorpay.com/v1/payments/" + urllib.parse.quote(txn_id), {"Authorization": "Basic " + auth})
        if not d:
            return None
        return dict(txn_id=d["id"], amount=d.get("amount", 0) / 100, status="success" if d.get("status") == "captured" else d.get("status"),
                    settlement_id=d.get("order_id") or "", currency=(d.get("currency") or "").upper())
