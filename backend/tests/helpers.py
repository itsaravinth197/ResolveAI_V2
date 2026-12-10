"""Helpers for domain tests that run without FastAPI (fresh SQLite database per test)."""
import copy, tempfile
from app import db, security


def fresh_db():
    d = tempfile.mkdtemp()
    db.configure(d)
    security.reset_secret_cache()
    db.init_db()
    return d


def sample_case(sid):
    from app.sample_data import SAMPLES
    s = next(x for x in SAMPLES if x["id"] == sid)
    c = copy.deepcopy(s["case"])
    c.setdefault("evidence", [])
    for e in c["evidence"]:
        e.setdefault("id", ""); e.setdefault("simulated", False); e.setdefault("data", {}); e.setdefault("source", ""); e.setdefault("description", "")
    return c, s
