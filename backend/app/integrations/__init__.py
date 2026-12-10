"""Pluggable external integrations. See base.py for the adapter contract."""
from .registry import ADAPTERS, get, status_all, verify_case_payments, check_tracking, logs, set_enabled  # noqa: F401
