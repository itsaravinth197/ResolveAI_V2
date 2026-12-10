import time, pytest
from helpers import fresh_db
from app import security
from app.security import AuthError, RateLimiter


def test_password_hash_roundtrip_and_salt():
    h1, h2 = security.hash_password("Correct-horse-9"), security.hash_password("Correct-horse-9")
    assert h1 != h2 and h1.startswith("scrypt$")                      # salted
    assert security.verify_password("Correct-horse-9", h1)
    assert not security.verify_password("correct-horse-9", h1)
    assert not security.verify_password("x", "not-a-hash")


def test_password_policy():
    assert security.password_problems("short1")
    assert security.password_problems("longpassword")                # no digit
    assert security.password_problems("1234567890")                  # no letter
    assert security.password_problems("Fine-password-1") == []


def test_token_roundtrip_tamper_and_expiry():
    fresh_db()
    tok, claims = security.issue_token("USR-1", "admin", 0, ttl=60)
    assert security.decode_token(tok)["sub"] == "USR-1"
    body, sig = tok.split(".")
    forged = security._b64(security._unb64(body).replace(b'"admin"', b'"reviewer"')) + "." + sig
    with pytest.raises(AuthError): security.decode_token(forged)
    with pytest.raises(AuthError): security.decode_token(tok, now=claims["exp"] + 1)
    with pytest.raises(AuthError): security.decode_token("garbage")


def test_production_requires_secret(monkeypatch):
    fresh_db()
    monkeypatch.setenv("RESOLVEAI_ENV", "production"); monkeypatch.delenv("RESOLVEAI_SECRET_KEY", raising=False)
    security.reset_secret_cache()
    with pytest.raises(RuntimeError): security.secret_key()
    monkeypatch.setenv("RESOLVEAI_SECRET_KEY", "short")
    with pytest.raises(RuntimeError): security.secret_key()
    monkeypatch.setenv("RESOLVEAI_SECRET_KEY", "x" * 40)
    assert security.secret_key() == b"x" * 40
    security.reset_secret_cache()


def test_webhook_signature_and_replay_window():
    body, ts = b'{"a":1}', str(int(time.time()))
    sig = security.sign_webhook("s3cret", ts, body)
    security.verify_webhook("s3cret", ts, body, sig)
    with pytest.raises(AuthError): security.verify_webhook("s3cret", ts, body + b" ", sig)
    with pytest.raises(AuthError): security.verify_webhook("other", ts, body, sig)
    old = str(int(time.time()) - 3600)
    with pytest.raises(AuthError): security.verify_webhook("s3cret", old, body, security.sign_webhook("s3cret", old, body))


def test_rate_limiter_window():
    rl = RateLimiter(3, 10)
    assert [rl.check("k", now=t)[0] for t in (0, 1, 2, 3)] == [True, True, True, False]
    assert rl.check("other", now=3)[0]
    assert rl.check("k", now=10.5)[0]                                   # oldest hit expired
