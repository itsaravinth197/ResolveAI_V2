import pytest
from helpers import fresh_db, sample_case
from app import auth, service, db
from app.security import AuthError, PermissionDenied


def test_first_user_is_admin_then_investigator(monkeypatch):
    fresh_db(); monkeypatch.setenv("RESOLVEAI_ALLOW_REGISTRATION", "true")
    a = auth.register("first@x.test", "First", "Password-123")
    b = auth.register("second@x.test", "Second", "Password-123")
    assert a["role"] == "admin" and b["role"] == "investigator"
    with pytest.raises(ValueError): auth.register("SECOND@x.test", "Dup", "Password-123")   # case-insensitive unique
    with pytest.raises(ValueError): auth.register("bad-email", "X", "Password-123")
    with pytest.raises(ValueError): auth.register("weak@x.test", "X", "short")


def test_registration_can_be_disabled(monkeypatch):
    fresh_db(); monkeypatch.setenv("RESOLVEAI_ALLOW_REGISTRATION", "false")
    with pytest.raises(PermissionDenied): auth.register("a@x.test", "A", "Password-123")


def test_password_not_stored_in_plain_text():
    fresh_db(); auth.create_user("p@x.test", "P", "Password-123")
    row = db.one("SELECT password_hash FROM users WHERE email='p@x.test'")
    assert "Password-123" not in row["password_hash"] and row["password_hash"].startswith("scrypt$")


def test_login_logout_and_revocation():
    fresh_db(); auth.create_user("u@x.test", "U", "Password-123", "reviewer")
    with pytest.raises(AuthError): auth.login("u@x.test", "wrong-pass-1")
    with pytest.raises(AuthError): auth.login("nobody@x.test", "Password-123")
    s = auth.login("U@X.test", "Password-123")
    u = auth.user_from_token(s["token"]); assert u["role"] == "reviewer"
    auth.logout(u)
    with pytest.raises(AuthError): auth.user_from_token(s["token"])
    s2 = auth.login("u@x.test", "Password-123"); u2 = auth.user_from_token(s2["token"])
    auth.change_password(u2, "Password-123", "New-password-456")     # revokes every session
    with pytest.raises(AuthError): auth.user_from_token(s2["token"])
    assert auth.login("u@x.test", "New-password-456")["token"]


def test_disabled_user_cannot_login_and_admin_cannot_lock_self_out():
    fresh_db()
    adm = auth.create_user("a@x.test", "A", "Password-123", "admin")
    inv = auth.create_user("i@x.test", "I", "Password-123", "investigator")
    tok = auth.login("i@x.test", "Password-123")["token"]
    auth.admin_update_user(adm, inv["id"], active=False)
    with pytest.raises(AuthError): auth.user_from_token(tok)
    with pytest.raises(AuthError): auth.login("i@x.test", "Password-123")
    with pytest.raises(ValueError): auth.admin_update_user(adm, adm["id"], role="reviewer")


def test_role_permissions():
    adm, inv, rev = ({"role": r, "id": r} for r in ("admin", "investigator", "reviewer"))
    assert auth.can(adm, "users:manage") and not auth.can(inv, "users:manage")
    assert auth.can(inv, "case:edit") and not auth.can(rev, "case:edit")
    assert auth.can(rev, "review:record") and not auth.can(inv, "review:record")
    with pytest.raises(PermissionDenied): auth.require(rev, "case:create")


def test_case_level_access_for_investigators():
    fresh_db()
    i1 = auth.create_user("i1@x.test", "I1", "Password-123", "investigator")
    i2 = auth.create_user("i2@x.test", "I2", "Password-123", "investigator")
    rev = auth.create_user("r@x.test", "R", "Password-123", "reviewer")
    c, _ = sample_case("S1")
    cid = service.create_case(c, owner_id=i1["id"])["id"]
    row = db.one("SELECT * FROM cases WHERE id=?", (cid,))
    assert auth.can_access_case(i1, row) and not auth.can_access_case(i2, row) and auth.can_access_case(rev, row)
    assert [x["id"] for x in service.list_cases(i2)] == [] and len(service.list_cases(i1)) == 1
    service.assign_case(cid, i2["id"])
    assert auth.can_access_case(i2, db.one("SELECT * FROM cases WHERE id=?", (cid,)))
    with pytest.raises(ValueError): service.assign_case(cid, rev["id"])   # reviewers cannot be assignees


def test_demo_users_seeded_once_without_hardcoded_password(monkeypatch):
    d = fresh_db(); monkeypatch.delenv("RESOLVEAI_DEMO_PASSWORD", raising=False); monkeypatch.setenv("RESOLVEAI_DEMO_MODE", "true")
    path = auth.seed_demo_users()
    assert path and "password:" in open(path).read()
    assert auth.seed_demo_users() is None and len(auth.list_users()) == 3
