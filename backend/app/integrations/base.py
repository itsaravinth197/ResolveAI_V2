"""Adapter contract, retry policy and sync logging.

Modes, shown verbatim in the UI so nobody mistakes a mock for a live connection:
  mock          built-in fixture data; no network. Always available.
  sandbox       a provider's TEST environment, enabled only when test credentials are configured.
  not_configured  credentials missing; the adapter refuses to run.
Live (production) credentials are deliberately refused by the sandbox adapters in this version.
"""
from __future__ import annotations
import json, time
from .. import db
from ..util import now_iso


class IntegrationError(Exception):
    def __init__(self, msg, retryable=False):
        super().__init__(msg)
        self.retryable = retryable


class Adapter:
    name = "base"
    label = "Base adapter"
    category = "payments"          # payments | logistics | ingestion
    capabilities: tuple = ()
    docs = ""

    def mode(self) -> str:
        return "mock"

    def config_status(self) -> dict:
        return {}

    # payments
    def lookup_payment(self, txn_id: str) -> dict | None:
        raise IntegrationError(f"{self.label} does not support payment lookup")

    # logistics
    def track(self, tracking_id: str) -> dict | None:
        raise IntegrationError(f"{self.label} does not support tracking")


def with_retry(fn, attempts=3, base_delay=0.25, sleep=time.sleep):
    """Call fn(); retry IntegrationError(retryable=True) with exponential backoff. Returns (value, attempts_used)."""
    last = None
    for i in range(1, attempts + 1):
        try:
            return fn(), i
        except IntegrationError as ex:
            last = ex
            if not ex.retryable or i == attempts:
                ex.attempts = i
                raise
            sleep(base_delay * (2 ** (i - 1)))
    raise last  # pragma: no cover


def log(integration, mode, case_id, operation, status, attempts, message, detail=None):
    db.execute("INSERT INTO integration_logs(ts,integration,mode,case_id,operation,status,attempts,message,detail) VALUES(?,?,?,?,?,?,?,?,?)",
               (now_iso(), integration, mode, case_id, operation, status, attempts, message[:500], json.dumps(detail or {}, default=str)[:20000]))
