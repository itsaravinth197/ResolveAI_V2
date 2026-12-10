"""Small shared helpers (time, parsing, hashing)."""
from __future__ import annotations
import hashlib, json, re, uuid
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def parse_dt(value) -> datetime | None:
    """Parse ISO-like dates/datetimes. Returns a naive UTC datetime or None."""
    if not value:
        return None
    s = str(value).strip().replace("Z", "+00:00")
    for fmt in (None, "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            dt = datetime.fromisoformat(s) if fmt is None else datetime.strptime(s, fmt)
            if dt.tzinfo:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except ValueError:
            continue
    return None


def days_between(a, b) -> float | None:
    da, db = parse_dt(a), parse_dt(b)
    if not da or not db:
        return None
    return (db - da).total_seconds() / 86400.0


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def inr(amount) -> str:
    try:
        return f"₹{float(amount):,.2f}".replace(".00", "")
    except (TypeError, ValueError):
        return str(amount)


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1}
