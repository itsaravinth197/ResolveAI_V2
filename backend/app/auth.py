"""Users, sessions and role-based access control.

Roles
  admin         everything, including user management and integration settings
  investigator  creates and investigates cases; sees only cases they own or are assigned to
  reviewer      sees every case, records human review decisions, runs what-if simulations; cannot edit case facts

Case-level rule: admins and reviewers can open any case; investigators only their own or assigned ones.
"""
from __future__ import annotations
import os, re, secrets, time
from . import db
from .security import (AuthError, PermissionDenied, hash_password, verify_password, dummy_verify, password_problems,
                       issue_token, decode_token, is_production)
from .util import now_iso, new_id

ROLES = ("admin", "investigator", "reviewer")
PERMISSIONS = {
    "admin": {"*"},
    "investigator": {"case:read", "case:create", "case:edit", "case:investigate", "evidence:add", "document:upload",
                     "whatif:run", "report:read", "audit:read", "analytics:read", "integrations:read", "integrations:run"},
    "reviewer": {"case:read", "review:record", "whatif:run", "report:read", "audit:read", "analytics:read", "integrations:read"},
}
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")


def public(u: dict | None) -> dict | None:
    if not u:
        return None
    return {k: u.get(k) for k in ("id", "email", "name", "role", "active", "created_at", "last_login_at", "is_demo")} | {
        "active": bool(u.get("active")), "is_demo": bool(u.get("is_demo")), "permissions": sorted(PERMISSIONS.get(u.get("role"), set()))}


def can(user: dict, perm: str) -> bool:
    perms = PERMISSIONS.get(user.get("role"), set())
    return "*" in perms or perm in perms


def require(user: dict, perm: str) -> None:
    if not can(user, perm):
        raise PermissionDenied(f"Your role ({user.get('role')}) does not allow '{perm}'.")


def can_access_case(user: dict, case_row: dict) -> bool:
    if user.get("role") in ("admin", "reviewer"):
        return True
    return user["id"] in (case_row.get("owner_id"), case_row.get("assignee_id"))


def accessible_case_filter(user: dict) -> tuple[str, tuple]:
    """SQL WHERE fragment restricting cases to what this user may see."""
    if user.get("role") in ("admin", "reviewer"):
        return "1=1", ()
    return "(owner_id=? OR assignee_id=?)", (user["id"], user["id"])


def _normalise_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not EMAIL_RE.match(e):
        raise ValueError("Enter a valid e-mail address.")
    return e


def registration_open() -> bool:
    default = "false" if is_production() else "true"
    return os.getenv("RESOLVEAI_ALLOW_REGISTRATION", default).lower() == "true"


def create_user(email: str, name: str, password: str, role: str = "investigator", is_demo: bool = False) -> dict:
    email = _normalise_email(email)
    name = (name or "").strip()
    if not 1 <= len(name) <= 120:
        raise ValueError("Name must be 1–120 characters.")
    if role not in ROLES:
        raise ValueError(f"Role must be one of {', '.join(ROLES)}.")
    problems = password_problems(password)
    if problems:
        raise ValueError("Password needs " + ", ".join(problems) + ".")
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise ValueError("An account with this e-mail already exists.")
    uid = new_id("USR")
    db.execute("INSERT INTO users(id,email,name,role,password_hash,active,token_version,created_at,is_demo) VALUES(?,?,?,?,?,1,0,?,?)",
               (uid, email, name, role, hash_password(password), now_iso(), 1 if is_demo else 0))
    return get_user(uid)


def register(email: str, name: str, password: str) -> dict:
    """Self-service registration. The first account in an empty system becomes admin; later ones are investigators."""
    if not registration_open():
        raise PermissionDenied("Self-registration is disabled. Ask an administrator for an account.")
    first = not db.one("SELECT id FROM users LIMIT 1")
    return create_user(email, name, password, "admin" if first else "investigator")


def get_user(uid: str) -> dict | None:
    return db.one("SELECT * FROM users WHERE id=?", (uid,))


def login(email: str, password: str, ip: str = "") -> dict:
    try:
        e = _normalise_email(email)
    except ValueError:
        e = ""
    u = db.one("SELECT * FROM users WHERE email=?", (e,)) if e else None
    if not u:
        dummy_verify(password or "")
        security_event(None, "LOGIN_FAILED", ip, "unknown account")
        raise AuthError("Incorrect e-mail or password.")
    if not verify_password(password or "", u["password_hash"]):
        security_event(u["id"], "LOGIN_FAILED", ip, "bad password")
        raise AuthError("Incorrect e-mail or password.")
    if not u["active"]:
        security_event(u["id"], "LOGIN_BLOCKED", ip, "account disabled")
        raise AuthError("This account is disabled.")
    token, claims = issue_token(u["id"], u["role"], u["token_version"])
    db.execute("UPDATE users SET last_login_at=? WHERE id=?", (now_iso(), u["id"]))
    security_event(u["id"], "LOGIN", ip, "")
    return dict(token=token, expires_at=claims["exp"], user=public(get_user(u["id"])))


def user_from_token(token: str) -> dict:
    claims = decode_token(token)
    if db.one("SELECT jti FROM revoked_tokens WHERE jti=?", (claims["jti"],)):
        raise AuthError("This session has been signed out.")
    u = get_user(claims["sub"])
    if not u or not u["active"]:
        raise AuthError("Account not found or disabled.")
    if u["token_version"] != claims["tv"]:
        raise AuthError("Session revoked. Please sign in again.")
    u["_jti"], u["_exp"] = claims["jti"], claims["exp"]
    return u


def logout(user: dict, ip: str = "") -> None:
    db.execute("INSERT OR IGNORE INTO revoked_tokens(jti,expires_at) VALUES(?,?)", (user["_jti"], user["_exp"]))
    db.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (int(time.time()),))
    security_event(user["id"], "LOGOUT", ip, "")


def logout_everywhere(user: dict) -> None:
    db.execute("UPDATE users SET token_version=token_version+1 WHERE id=?", (user["id"],))
    security_event(user["id"], "SESSIONS_REVOKED", "", "")


def change_password(user: dict, current: str, new: str) -> None:
    if not verify_password(current or "", get_user(user["id"])["password_hash"]):
        raise AuthError("Current password is incorrect.")
    problems = password_problems(new)
    if problems:
        raise ValueError("Password needs " + ", ".join(problems) + ".")
    db.execute("UPDATE users SET password_hash=?, token_version=token_version+1 WHERE id=?", (hash_password(new), user["id"]))
    security_event(user["id"], "PASSWORD_CHANGED", "", "all sessions revoked")


def update_profile(user: dict, name: str) -> dict:
    name = (name or "").strip()
    if not 1 <= len(name) <= 120:
        raise ValueError("Name must be 1–120 characters.")
    db.execute("UPDATE users SET name=? WHERE id=?", (name, user["id"]))
    return public(get_user(user["id"]))


def list_users() -> list[dict]:
    return [public(u) for u in db.rows("SELECT * FROM users ORDER BY created_at")]


def admin_update_user(actor: dict, uid: str, role: str | None = None, active: bool | None = None) -> dict:
    u = get_user(uid)
    if not u:
        raise ValueError("User not found.")
    if uid == actor["id"] and (role not in (None, "admin") or active is False):
        raise ValueError("You cannot remove your own admin role or disable your own account.")
    if role is not None:
        if role not in ROLES:
            raise ValueError(f"Role must be one of {', '.join(ROLES)}.")
        db.execute("UPDATE users SET role=?, token_version=token_version+1 WHERE id=?", (role, uid))
    if active is not None:
        db.execute("UPDATE users SET active=?, token_version=token_version+1 WHERE id=?", (1 if active else 0, uid))
    security_event(actor["id"], "USER_UPDATED", "", f"{uid}: role={role} active={active}")
    return public(get_user(uid))


def security_event(actor: str | None, etype: str, ip: str, detail: str) -> None:
    db.execute("INSERT INTO security_events(ts,actor,event_type,ip,detail) VALUES(?,?,?,?,?)", (now_iso(), actor, etype, ip, detail))


def security_events(limit: int = 200) -> list[dict]:
    return db.rows("SELECT * FROM security_events ORDER BY id DESC LIMIT ?", (limit,))


# ------------------------------------------------------------------ demo accounts
DEMO_USERS = [("admin@resolveai.demo", "Asha Admin", "admin"),
              ("investigator@resolveai.demo", "Ishaan Investigator", "investigator"),
              ("reviewer@resolveai.demo", "Riya Reviewer", "reviewer")]


def demo_mode() -> bool:
    return os.getenv("RESOLVEAI_DEMO_MODE", "false" if is_production() else "true").lower() == "true"


def seed_demo_users() -> str | None:
    """Create the three demo accounts once, in demo mode only.

    The password comes from RESOLVEAI_DEMO_PASSWORD. If it is unset a random one is generated, written to
    <data dir>/demo_credentials.txt and returned, so no credential is hard-coded in source."""
    if not demo_mode() or db.one("SELECT id FROM users WHERE is_demo=1 LIMIT 1"):
        return None
    pw = os.getenv("RESOLVEAI_DEMO_PASSWORD") or ("Demo-" + secrets.token_urlsafe(9) + "7")
    for email, name, role in DEMO_USERS:
        if not db.one("SELECT id FROM users WHERE email=?", (email,)):
            create_user(email, name, pw, role, is_demo=True)
    if not os.getenv("RESOLVEAI_DEMO_PASSWORD"):
        path = db.DATA_DIR / "demo_credentials.txt"
        path.write_text("ResolveAI demo accounts (demo mode only)\n" + "\n".join(f"{e} ({r})" for e, _, r in DEMO_USERS) + f"\npassword: {pw}\n")
        return str(path)
    return None
