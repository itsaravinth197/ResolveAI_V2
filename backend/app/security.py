"""Security primitives built on the Python standard library.

* Passwords: scrypt (memory-hard KDF) with a per-password random salt, constant-time comparison.
* Tokens: compact HMAC-SHA256 signed tokens (JWT-like, but deliberately minimal: one algorithm, no "alg"
  header to negotiate, so algorithm-confusion attacks do not apply). Tokens carry an expiry, a unique id
  (for logout/revocation) and the user's token_version (to revoke every session of a user at once).
* Rate limiting: in-process sliding window. Suitable for a single instance; a multi-instance deployment
  needs a shared store (documented in docs/SECURITY.md).
"""
from __future__ import annotations
import base64, hashlib, hmac, json, os, secrets, threading, time
from collections import defaultdict, deque
from pathlib import Path

SCRYPT_N, SCRYPT_R, SCRYPT_P, DKLEN = 2 ** 14, 8, 1, 32
MIN_PASSWORD = 10
TOKEN_TTL_SECONDS = int(os.getenv("RESOLVEAI_TOKEN_TTL_SECONDS", str(8 * 3600)))


class AuthError(Exception):
    """Authentication failed (401)."""


class PermissionDenied(Exception):
    """Authenticated but not allowed (403)."""


# ------------------------------------------------------------------ passwords
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def password_problems(pw: str) -> list[str]:
    problems = []
    if len(pw or "") < MIN_PASSWORD:
        problems.append(f"at least {MIN_PASSWORD} characters")
    if not any(ch.isalpha() for ch in pw or ""):
        problems.append("at least one letter")
    if not any(ch.isdigit() for ch in pw or ""):
        problems.append("at least one digit")
    if len(pw or "") > 256:
        problems.append("at most 256 characters")
    return problems


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=DKLEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt((pw or "").encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(_unb64(dk)))
        return hmac.compare_digest(calc, _unb64(dk))
    except (ValueError, TypeError):
        return False


# A fixed hash used to equalise timing when the e-mail does not exist (prevents user enumeration by timing).
_DUMMY_HASH = None


def dummy_verify(pw: str) -> None:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("timing-equaliser-0")
    verify_password(pw, _DUMMY_HASH)


# ------------------------------------------------------------------ secret key
_secret_cache: bytes | None = None


def is_production() -> bool:
    return os.getenv("RESOLVEAI_ENV", "development").lower() == "production"


def secret_key() -> bytes:
    """RESOLVEAI_SECRET_KEY is required in production. In development a random key is generated once and
    stored in the data directory (mode 600) so restarts keep sessions valid."""
    global _secret_cache
    if _secret_cache:
        return _secret_cache
    env = os.getenv("RESOLVEAI_SECRET_KEY", "")
    if env:
        if len(env) < 32:
            raise RuntimeError("RESOLVEAI_SECRET_KEY must be at least 32 characters.")
        _secret_cache = env.encode()
        return _secret_cache
    if is_production():
        raise RuntimeError("RESOLVEAI_SECRET_KEY must be set when RESOLVEAI_ENV=production.")
    from . import db
    path = Path(db.DATA_DIR) / ".secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        try:
            os.chmod(path, 0o600)
        except OSError:  # pragma: no cover - Windows
            pass
    _secret_cache = path.read_text().strip().encode()
    return _secret_cache


def reset_secret_cache() -> None:
    global _secret_cache
    _secret_cache = None


# ------------------------------------------------------------------ tokens
def issue_token(user_id: str, role: str, token_version: int, ttl: int | None = None, now: float | None = None) -> tuple[str, dict]:
    now = int(now if now is not None else time.time())
    claims = {"sub": user_id, "role": role, "tv": token_version, "iat": now, "exp": now + (ttl or TOKEN_TTL_SECONDS),
              "jti": secrets.token_urlsafe(12), "typ": "resolveai.access"}
    body = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    sig = _b64(hmac.new(secret_key(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}", claims


def decode_token(token: str, now: float | None = None) -> dict:
    try:
        body, sig = token.split(".")
    except (ValueError, AttributeError):
        raise AuthError("Malformed token.")
    expected = _b64(hmac.new(secret_key(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise AuthError("Invalid token signature.")
    try:
        claims = json.loads(_unb64(body))
    except ValueError:
        raise AuthError("Malformed token.")
    if claims.get("typ") != "resolveai.access":
        raise AuthError("Wrong token type.")
    if int(claims.get("exp", 0)) < int(now if now is not None else time.time()):
        raise AuthError("Session expired. Please sign in again.")
    return claims


# ------------------------------------------------------------------ webhook signatures
def sign_webhook(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def verify_webhook(secret: str, timestamp: str, body: bytes, signature: str, tolerance: int = 300, now: float | None = None) -> None:
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        raise AuthError("Missing or invalid webhook timestamp.")
    if abs(int(now if now is not None else time.time()) - ts) > tolerance:
        raise AuthError("Webhook timestamp outside the allowed window (possible replay).")
    if not signature or not hmac.compare_digest(sign_webhook(secret, timestamp, body), signature):
        raise AuthError("Invalid webhook signature.")


# ------------------------------------------------------------------ rate limiting
class RateLimiter:
    """Sliding-window limiter: at most `limit` events per `window` seconds per key."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> tuple[bool, int]:
        now = now if now is not None else time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False, max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
