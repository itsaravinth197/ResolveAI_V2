"""ResolveAI API (FastAPI).

Every /api route except health, auth and the signed webhook requires a bearer token. Case routes check the role
permission AND case-level access; a case the user may not see returns 404 so its existence is not disclosed."""
from __future__ import annotations
import json, os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:  # optional .env support (must run before modules read environment variables)
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except Exception:
    pass

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from . import analytics, auth, db, documents, llm, report, service, webhooks
from . import integrations as integ
from .logging_setup import configure_logging, log_request
from .sample_data import SAMPLES
from .schemas import CaseIn, EvidenceItem
from .security import AuthError, PermissionDenied, RateLimiter, is_production, secret_key
from .whatif import TEMPLATES, build_items

VERSION = "2.0.0"
logger = configure_logging()


@asynccontextmanager
async def lifespan(_):
    db.init_db()
    secret_key()  # fail fast in production when the key is missing
    path = auth.seed_demo_users()
    if path:
        logger.warning("Demo accounts created. Password written to %s (set RESOLVEAI_DEMO_PASSWORD to choose one).", path)
    yield


app = FastAPI(lifespan=lifespan, title="ResolveAI", version=VERSION,
              description="Explainable multi-agent platform for evidence-based dispute investigation and resolution",
              docs_url=None if is_production() else "/docs", redoc_url=None)

ORIGINS = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Content-Type", "Authorization"], allow_credentials=False)

LIMIT_API = RateLimiter(int(os.getenv("RESOLVEAI_RATE_LIMIT_PER_MINUTE", "600")), 60)
LIMIT_LOGIN = RateLimiter(10, 60)
LIMIT_REGISTER = RateLimiter(5, 600)
LIMIT_UPLOAD = RateLimiter(30, 60)
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; frame-src 'self' blob:; frame-ancestors 'none'; "
       "base-uri 'self'; form-action 'self'; object-src 'none'")


def client_ip(request: Request) -> str:
    if os.getenv("RESOLVEAI_TRUST_PROXY", "false").lower() == "true":
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path != "/api/health":
            ok, retry = LIMIT_API.check(client_ip(request))
            if not ok:
                return JSONResponse({"detail": "Too many requests. Slow down and retry shortly."}, status_code=429, headers={"Retry-After": str(retry)})
        response = await log_request(request, call_next, logger)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if not path.startswith(("/docs", "/openapi.json")):
            h.setdefault("Content-Security-Policy", CSP)
        if is_production():
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        return response


app.add_middleware(SecurityMiddleware)


# ------------------------------------------------------------------ errors
@app.exception_handler(service.NotFound)
async def _nf(_, e):
    return JSONResponse(status_code=404, content=dict(detail=str(e)))


@app.exception_handler(ValueError)
async def _ve(_, e):
    return JSONResponse(status_code=400, content=dict(detail=str(e)))


@app.exception_handler(AuthError)
async def _ae(_, e):
    return JSONResponse(status_code=401, content=dict(detail=str(e)), headers={"WWW-Authenticate": "Bearer"})


@app.exception_handler(PermissionDenied)
async def _pd(_, e):
    return JSONResponse(status_code=403, content=dict(detail=str(e)))


# ------------------------------------------------------------------ auth dependencies
def current_user(request: Request) -> dict:
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        raise AuthError("Sign in required.")
    return auth.user_from_token(h[7:].strip())


def actor(u: dict) -> str:
    return f"{u['name']} ({u['role']})"


def need(perm: str):
    def dep(u: dict = Depends(current_user)) -> dict:
        auth.require(u, perm)
        return u
    return dep


def case_for(cid: str, u: dict, perm: str) -> dict:
    auth.require(u, perm)
    row = db.one("SELECT id, owner_id, assignee_id FROM cases WHERE id=?", (cid,))
    if not row or not auth.can_access_case(u, row):
        raise service.NotFound(f"Case {cid} not found")
    return row


# ------------------------------------------------------------------ input models
class LoginIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=256)


class RegisterIn(LoginIn):
    name: str = Field(..., min_length=1, max_length=120)


class PasswordIn(BaseModel):
    current_password: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=256)


class ProfileIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class UserCreateIn(RegisterIn):
    role: str = "investigator"


class UserPatchIn(BaseModel):
    role: Optional[str] = None
    active: Optional[bool] = None


class ReviewIn(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|modify|request_evidence)$")
    note: str = Field("", max_length=4000)
    reviewer: str = ""  # ignored: the reviewer is the signed-in user (kept for backwards compatibility)


class SimSel(BaseModel):
    template: str
    params: dict[str, Any] = {}


class SimIn(BaseModel):
    selections: list[SimSel] = Field(..., min_length=1, max_length=10)
    name: str = Field("", max_length=120)


class CompareIn(BaseModel):
    simulation_ids: list[str] = Field(..., min_length=1, max_length=4)


class AssignIn(BaseModel):
    assignee_id: Optional[str] = None


class EnableIn(BaseModel):
    enabled: bool


# ------------------------------------------------------------------ public
@app.get("/api/health")
def health():
    try:
        db.one("SELECT 1 AS ok"); db_ok = True
    except Exception:  # pragma: no cover
        db_ok = False
    return dict(status="ok" if db_ok else "degraded", version=VERSION, database="sqlite", database_ok=db_ok, schema_version=db.schema_version() if db_ok else None,
                llm_enabled=llm.enabled(), llm_provider="groq" if llm.enabled() else None, ocr_available=documents.ocr_available(),
                decision_engine="rule-based", demo_mode=auth.demo_mode(), registration_open=auth.registration_open())


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    ip = client_ip(request)
    ok, retry = LIMIT_LOGIN.check(f"{ip}|{body.email.lower()}")
    if not ok:
        raise HTTPException(429, "Too many sign-in attempts. Try again shortly.", headers={"Retry-After": str(retry)})
    return auth.login(body.email, body.password, ip)


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, request: Request):
    ok, retry = LIMIT_REGISTER.check(client_ip(request))
    if not ok:
        raise HTTPException(429, "Too many registrations from this address.", headers={"Retry-After": str(retry)})
    auth.register(body.email, body.name, body.password)
    return auth.login(body.email, body.password, client_ip(request))


@app.post("/api/webhooks/evidence", status_code=202)
async def webhook(request: Request):
    raw = await request.body()
    try:
        return webhooks.ingest(raw, request.headers.get("x-resolveai-timestamp", ""), request.headers.get("x-resolveai-signature", ""))
    except RuntimeError as ex:
        raise HTTPException(503, str(ex))


# ------------------------------------------------------------------ session & profile
@app.get("/api/auth/me")
def me(u: dict = Depends(current_user)):
    return auth.public(u)


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, u: dict = Depends(current_user)):
    auth.logout(u, client_ip(request))


@app.post("/api/auth/logout-all", status_code=204)
def logout_all(u: dict = Depends(current_user)):
    auth.logout_everywhere(u)


@app.post("/api/auth/password", status_code=204)
def change_password(body: PasswordIn, u: dict = Depends(current_user)):
    auth.change_password(u, body.current_password, body.new_password)


@app.patch("/api/auth/me")
def update_me(body: ProfileIn, u: dict = Depends(current_user)):
    return auth.update_profile(u, body.name)


# ------------------------------------------------------------------ users (admin)
@app.get("/api/users")
def users(u: dict = Depends(need("users:manage"))):
    return auth.list_users()


@app.post("/api/users", status_code=201)
def create_user(body: UserCreateIn, u: dict = Depends(need("users:manage"))):
    nu = auth.create_user(body.email, body.name, body.password, body.role)
    auth.security_event(u["id"], "USER_CREATED", "", f"{nu['id']} as {body.role}")
    return auth.public(nu)


@app.patch("/api/users/{uid}")
def patch_user(uid: str, body: UserPatchIn, u: dict = Depends(need("users:manage"))):
    return auth.admin_update_user(u, uid, body.role, body.active)


@app.get("/api/security/events")
def sec_events(u: dict = Depends(need("users:manage"))):
    return auth.security_events()


# ------------------------------------------------------------------ dashboard & analytics
@app.get("/api/dashboard")
def dashboard(u: dict = Depends(need("analytics:read"))):
    return service.dashboard(u)


@app.get("/api/analytics")
def get_analytics(date_from: str = Query("", max_length=10), date_to: str = Query("", max_length=10), status: str = "", category: str = "",
                  include_demo: bool = True, u: dict = Depends(need("analytics:read"))):
    return analytics.compute(u, date_from, date_to, status, category, include_demo)


# ------------------------------------------------------------------ samples
@app.get("/api/samples")
def samples(u: dict = Depends(current_user)):
    return [dict(id=s["id"], name=s["name"], category=s["category"], summary=s["summary"], expected_outcome=s["expected_outcome"],
                 expected_notes=s["expected_notes"], amount=s["case"]["order"]["amount"]) for s in SAMPLES]


@app.post("/api/samples/{sid}/load")
def load_sample(sid: str, investigate: bool = False, u: dict = Depends(need("case:create"))):
    s = next((x for x in SAMPLES if x["id"] == sid), None)
    if not s:
        raise HTTPException(404, "Unknown sample")
    case = CaseIn(**s["case"]).model_dump()
    created = service.create_case(case, actor=actor(u), source=f"sample {sid}", owner_id=u["id"], is_demo=True)
    for d in s.get("documents", []):
        service.add_document(created["id"], d["filename"], d["text"].encode(), d["kind"], actor=actor(u))
    return service.run_investigation(created["id"], trigger="initial investigation", actor=actor(u)) if investigate else service.get_case(created["id"])


# ------------------------------------------------------------------ cases
@app.get("/api/cases")
def cases(u: dict = Depends(need("case:read"))):
    return service.list_cases(u)


@app.post("/api/cases", status_code=201)
def create_case(c: CaseIn, u: dict = Depends(need("case:create"))):
    return service.create_case(c.model_dump(), actor=actor(u), owner_id=u["id"])


@app.get("/api/cases/{cid}")
def get_case(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    return service.get_case(cid)


@app.put("/api/cases/{cid}")
def update_case(cid: str, c: CaseIn, u: dict = Depends(current_user)):
    case_for(cid, u, "case:edit")
    return service.update_case(cid, c.model_dump(), actor=actor(u))


@app.delete("/api/cases/{cid}", status_code=204)
def delete_case(cid: str, u: dict = Depends(current_user)):
    row = case_for(cid, u, "case:edit")
    if u["role"] != "admin" and row.get("owner_id") != u["id"]:
        raise PermissionDenied("Only the case owner or an admin can delete a case.")
    service.delete_case(cid)


@app.post("/api/cases/{cid}/assign")
def assign(cid: str, body: AssignIn, u: dict = Depends(need("users:manage"))):
    case_for(cid, u, "case:read")
    return service.assign_case(cid, body.assignee_id, actor=actor(u))


@app.post("/api/cases/{cid}/documents", status_code=201)
async def upload(cid: str, file: UploadFile = File(...), kind: str = Form("other"), u: dict = Depends(current_user)):
    case_for(cid, u, "document:upload")
    ok, retry = LIMIT_UPLOAD.check(u["id"])
    if not ok:
        raise HTTPException(429, "Upload limit reached. Try again shortly.", headers={"Retry-After": str(retry)})
    # Read at most MAX_BYTES + 1 so oversized uploads are rejected without buffering an unbounded body.
    data = await file.read(documents.MAX_BYTES + 1)
    if len(data) > documents.MAX_BYTES:
        raise HTTPException(413, "File is larger than 10 MB.")
    return service.add_document(cid, file.filename or "upload", data, kind, actor=actor(u))


@app.get("/api/cases/{cid}/documents/{did}/text")
def doc_text(cid: str, did: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    d = db.one("SELECT id, filename, kind, text, extracted, warnings, sha256, size, uploaded_at FROM documents WHERE id=? AND case_id=?", (did, cid))
    if not d:
        raise HTTPException(404, "Document not found")
    d["extracted"] = json.loads(d["extracted"] or "{}"); d["warnings"] = json.loads(d["warnings"] or "[]")
    return d


@app.get("/api/cases/{cid}/documents/{did}/file")
def doc_file(cid: str, did: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    d = db.one("SELECT filename, mime, stored_path FROM documents WHERE id=? AND case_id=?", (did, cid))
    if not d:
        raise HTTPException(404, "Document not found")
    p = Path(d["stored_path"]).resolve()
    if db.UPLOAD_DIR.resolve() not in p.parents or not p.is_file():
        raise HTTPException(404, "Stored file missing")
    # attachment + nosniff: the browser downloads rather than renders uploaded content
    return FileResponse(p, media_type=d["mime"], filename=d["filename"], content_disposition_type="attachment")


@app.post("/api/cases/{cid}/investigate")
def investigate(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:investigate")
    return service.run_investigation(cid, trigger="manual run" if service.latest_investigation(cid) else "initial investigation", actor=actor(u))


@app.get("/api/cases/{cid}/investigations")
def investigations(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    return [dict(id=r["id"], created_at=r["created_at"], simulated=bool(r["simulated"]), label=r["label"], trigger=r["trigger"], outcome=r["outcome"], sufficiency=r["sufficiency"])
            for r in db.rows("SELECT id,created_at,simulated,label,trigger,outcome,sufficiency FROM investigations WHERE case_id=? ORDER BY created_at, rowid", (cid,))]


@app.post("/api/cases/{cid}/evidence")
def add_evidence(cid: str, e: EvidenceItem, u: dict = Depends(current_user)):
    case_for(cid, u, "evidence:add")
    item = e.model_dump(); item["simulated"] = False  # real evidence can never be flagged simulated by a client
    return service.add_evidence(cid, item, actor=actor(u))


# ------------------------------------------------------------------ what-if
@app.get("/api/whatif/templates")
def whatif_templates(u: dict = Depends(current_user)):
    return TEMPLATES


@app.post("/api/cases/{cid}/whatif")
def whatif(cid: str, body: SimIn, u: dict = Depends(current_user)):
    case_for(cid, u, "whatif:run")
    case = service.load_case(cid)
    ids = {t["id"] for t in TEMPLATES}
    if any(s.template not in ids for s in body.selections):
        raise HTTPException(400, "Choose at least one valid hypothetical evidence item.")
    items = build_items([s.model_dump() for s in body.selections], float(case["order"]["amount"]))
    return service.simulate(cid, items, actor=actor(u), name=body.name)


@app.get("/api/cases/{cid}/simulations")
def simulations(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    return service.list_simulations(cid)


@app.post("/api/cases/{cid}/simulations/compare")
def compare(cid: str, body: CompareIn, u: dict = Depends(current_user)):
    case_for(cid, u, "case:read")
    return service.compare_simulations(cid, body.simulation_ids)


# ------------------------------------------------------------------ review, audit, reports
@app.post("/api/cases/{cid}/review")
def review(cid: str, r: ReviewIn, u: dict = Depends(current_user)):
    case_for(cid, u, "review:record")
    return service.review(cid, r.action, actor(u), r.note)


@app.get("/api/cases/{cid}/audit")
def audit(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "audit:read")
    return dict(events=db.audit_events(cid), verification=db.verify_chain(cid))


@app.get("/api/cases/{cid}/audit/verify")
def verify(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "audit:read")
    return db.verify_chain(cid)


@app.get("/api/cases/{cid}/export.json")
def export_case(cid: str, u: dict = Depends(current_user)):
    """Portable case bundle with investigation history and integrity metadata."""
    case_for(cid, u, "report:read")
    view = service.get_case(cid)
    history = []
    for row in db.rows("SELECT id,created_at,simulated,label,trigger,outcome,sufficiency,result FROM investigations WHERE case_id=? ORDER BY created_at,rowid", (cid,)):
        row["simulated"] = bool(row["simulated"]); row["result"] = json.loads(row["result"]); history.append(row)
    docs = [{k: d.get(k) for k in ("id", "filename", "kind", "mime", "size", "sha256", "text", "extracted", "warnings", "uploaded_at")} for d in service.docs_for(cid, with_text=True)]
    db.audit(cid, actor(u), "CASE_EXPORTED", dict(format="json"))
    payload = {"format": "resolveai.case-export", "version": 2, "exported_at": datetime.now(timezone.utc).isoformat(), "exported_by": actor(u),
               "case": view, "documents": docs, "investigations": history, "audit": db.audit_events(cid), "integrity": db.verify_chain(cid)}
    return JSONResponse(payload, headers={"Content-Disposition": f'attachment; filename="ResolveAI-{cid}-export.json"'})


@app.get("/api/cases/{cid}/report.pdf")
def report_pdf(cid: str, u: dict = Depends(current_user)):
    case_for(cid, u, "report:read")
    cv = service.get_case(cid)
    sims = [dict(created_at=r["created_at"], label=r["label"], outcome=r["outcome"]) for r in db.rows("SELECT created_at,label,outcome FROM investigations WHERE case_id=? AND simulated=1 ORDER BY created_at", (cid,))]
    docs = service.docs_for(cid, with_text=False)
    pdf = report.build_pdf(cv, docs, db.audit_events(cid), db.verify_chain(cid), sims)
    db.audit(cid, actor(u), "REPORT_GENERATED", dict(bytes=len(pdf), investigation_id=cv["investigation_id"]))
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="ResolveAI-{cid}.pdf"'})


# ------------------------------------------------------------------ integrations
@app.get("/api/integrations")
def integrations(u: dict = Depends(need("integrations:read"))):
    return integ.status_all()


@app.put("/api/integrations/{name}")
def set_integration(name: str, body: EnableIn, u: dict = Depends(need("integrations:manage"))):
    return integ.set_enabled(name, body.enabled, actor(u))


@app.get("/api/integrations/logs")
def integration_logs(integration: str = "", u: dict = Depends(need("integrations:read"))):
    return integ.logs(integration=integration or None)


@app.post("/api/cases/{cid}/integrations/{name}/verify-payments")
def verify_payments(cid: str, name: str, u: dict = Depends(current_user)):
    case_for(cid, u, "integrations:run")
    return integ.verify_case_payments(name, cid, service.load_case(cid))


@app.post("/api/cases/{cid}/integrations/{name}/track")
def track(cid: str, name: str, u: dict = Depends(current_user)):
    case_for(cid, u, "integrations:run")
    return integ.check_tracking(name, cid, service.load_case(cid))


# ------------------------------------------------------------------ SPA
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Unknown API route")
        f = (DIST / path).resolve()
        return FileResponse(f if path and f.is_file() and DIST.resolve() in f.parents else DIST / "index.html")
