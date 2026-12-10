# Deployment

## Docker (single machine)

```bash
cp .env.example .env
# set RESOLVEAI_SECRET_KEY (python -c "import secrets; print(secrets.token_urlsafe(48))")
# for a demo also set RESOLVEAI_DEMO_PASSWORD
docker compose up --build        # http://localhost:8000
```
Data (SQLite, uploads, generated secrets) lives in the `resolveai-data` volume. Health check: `GET /api/health`
(reports `schema_version`). Migrations run automatically and idempotently at start-up.

## Windows (PowerShell)

`powershell -ExecutionPolicy Bypass -File .\run.ps1` builds the UI and serves everything on port 8000. For hot reload,
run `uvicorn app.main:app --reload --port 8000` in `backend` and `npm run dev` in `frontend` (Vite proxies `/api`).

## Production checklist

* `RESOLVEAI_ENV=production`, a 32+ character `RESOLVEAI_SECRET_KEY`, exact `CORS_ORIGINS`.
* Production defaults: demo mode off, self-registration off, `/docs` off, HSTS on. Create the first admin with
  `RESOLVEAI_ALLOW_REGISTRATION=true` once (the first account becomes admin), then turn it off.
* Terminate TLS at a reverse proxy; set `RESOLVEAI_TRUST_PROXY=true` only behind it.
* One instance only (in-process rate limits, SQLite). Back up the data volume; it contains case files.
* Commit a regenerated `frontend/package-lock.json` so builds are reproducible.
* Read docs/SECURITY.md "Out of scope" before exposing it publicly.
