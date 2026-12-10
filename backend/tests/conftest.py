import os, sys, tempfile, pathlib
tmp = tempfile.mkdtemp()
os.environ["RESOLVEAI_DATA_DIR"] = tmp
os.environ["RESOLVEAI_DEMO_PASSWORD"] = "Demo-Test-Pass-2026"
os.environ["RESOLVEAI_WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ["RESOLVEAI_RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ.pop("GROQ_API_KEY", None)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pytest

DEMO_PW = os.environ["RESOLVEAI_DEMO_PASSWORD"]


@pytest.fixture(scope="session")
def app_client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


def _login(c, email):
    r = c.post("/api/auth/login", json=dict(email=email, password=DEMO_PW))
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


class AuthedClient:
    """Wraps TestClient so existing tests keep their call style while sending a bearer token."""
    def __init__(self, c, headers):
        self.c, self.h = c, headers
    def __getattr__(self, m):
        def call(url, **kw):
            kw["headers"] = {**self.h, **kw.get("headers", {})}
            return getattr(self.c, m)(url, **kw)
        return call


@pytest.fixture(scope="session")
def client(app_client):
    return AuthedClient(app_client, _login(app_client, "admin@resolveai.demo"))


@pytest.fixture(scope="session")
def investigator(app_client):
    return AuthedClient(app_client, _login(app_client, "investigator@resolveai.demo"))


@pytest.fixture(scope="session")
def reviewer(app_client):
    return AuthedClient(app_client, _login(app_client, "reviewer@resolveai.demo"))


@pytest.fixture(autouse=True)
def _restore_api_database():
    """Domain tests point the app at throw-away databases; put the shared API database back afterwards."""
    yield
    from app import db, security
    db.configure(tmp)
    security.reset_secret_cache()
