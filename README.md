<div align="center">

# 🛡️ ResolveAI

### An explainable multi-agent platform for evidence-based dispute investigation and resolution

**Every decision deserves evidence.**

Python · FastAPI · React · TypeScript · SQLite · deterministic agents · optional LLM narration

</div>

ResolveAI investigates e-commerce payment, delivery and refund disputes. Five agents check payment records, delivery proof,
policy clauses and cross-document consistency; a coordinator recommends a next step and explains it. It does not pick a
winner on instinct: when evidence is missing it says exactly what to request and why, and a human makes every final decision.

> **Screenshots** in `docs/screenshots/` show the v1 interface. v2 adds sign-in, a dark theme, an analytics dashboard,
> explainability and evidence-explorer tabs, integrations and user pages. Fresh screenshots are on the to-do list.

## The problem

A dispute is spread across five parties that disagree: customer, seller, payment gateway, courier and the written policy.
Manual review is slow and inconsistent; a chatbot that "just decides" is confident without evidence. Neither leaves a trail
a business, auditor or regulator can check.

## The approach

| Innovation | What it means in practice |
|---|---|
| **Multi-agent investigation** | Payment, Fulfilment, Policy and Evidence Consistency agents produce structured findings; the Coordinator applies explicit, per-dispute-type rules. |
| **Cross-document contradiction detection** | Claims vs records, claims vs claims, documents vs case record, invoice vs bank statement, identifiers, dates, serials, tracking numbers. |
| **Explainable decisions** | Per agent: inputs, evidence examined, rules applied (pass/fail), findings, missing information, a rule-derived confidence label, and whether human review is needed. |
| **What-if simulation** | Add hypothetical evidence, name and save scenarios, compare up to four side by side. Simulations never touch the real case. |
| **Evidence provenance** | Every extracted fact records its document, page, line and source snippet; contradictions point to where the disputed value appears. |
| **Human in the loop** | Reviewers approve, modify, reject or request evidence under their signed-in identity, written to a hash-chained audit log. |

## What is implemented (v2.0)

| Area | Status |
|---|---|
| Five agents, evidence requests, sufficiency checklist, rule-based decisions | Working, deterministic (60/60 identical re-runs in the benchmark) |
| Per-agent explainability trace and coordinator unresolved questions | Working (new in v2) |
| Document intelligence: PDF (PyMuPDF, pypdf fallback), images and scans (Tesseract OCR), text; facts with page/line provenance; type suggestion; exact and near-duplicate detection; document-level conflicts; expected-document checklist | Working (new in v2) |
| Authentication (scrypt hashes, signed expiring tokens, logout and revoke-all), roles (admin / investigator / reviewer), case-level access | Working (new in v2) |
| Rate limiting, security headers + CSP, magic-byte upload validation, attachment-only downloads, security event log | Working (new in v2) |
| Analytics dashboard with date / status / category / demo filters, trends, outcomes, decision time, evidence sources, workload, agent performance | Working, computed from stored rows (new in v2) |
| Evidence graph with customer, seller and order nodes, document-conflict nodes, click-to-inspect panel | Working (extended in v2) |
| Saved, named what-if scenarios and side-by-side comparison | Working (new in v2) |
| Integrations: mock gateway and mock courier (fixture data, always labelled MOCK), signed evidence webhook, retry with backoff, sync log | Working (new in v2) |
| Stripe and Razorpay **test-mode** adapters | Implemented, **not exercised against the real providers** (no credentials or network during development). Live keys are refused. |
| Versioned schema migrations, structured JSON request logs, health check with schema version | Working (new in v2) |
| PDF report (now with explainability and document analysis), JSON case export, tamper-evident audit chain (now also covering simulations) | Working |
| Light and dark themes, toasts, empty/error/loading states | Working (new in v2) |
| 60-scenario synthetic benchmark with evaluator | Working (new in v2) — see the caveat below |
| LLM narration (Groq) | Implemented, not exercised in development (no key). Never changes a decision. |

## Design decisions you should know about

* **Decisions are rule-based, not LLM-generated.** The optional LLM only rewrites the final summary and is labelled.
* **Confidence is a label, not a probability.** "high / medium / low" is derived from which rules failed and what is missing, and says so.
* **Document conflicts that the Consistency Agent does not already handle are flagged for the reviewer but do not change the rule-based outcome** in this version. Order-ID, transaction-ID and invoice-amount mismatches *are* contradictions that affect the decision.
* **Integrations compare, they do not write.** A provider result never changes case evidence on its own; a person adds evidence explicitly.
* **No new crypto dependencies.** Password hashing (scrypt) and token signing (HMAC-SHA256) use the Python standard library.
* **An inaccessible case returns 404, not 403**, so case IDs cannot be probed.
* **SQLite is the supported database.** Migrations are versioned and idempotent; PostgreSQL is a documented next step (docs/ARCHITECTURE.md), not a claim.
* **The audit check proves integrity, not authenticity**, and image content is never interpreted (no computer vision).

## Quick start

Requirements: Python 3.10+, Node 18+. Optional: Tesseract (OCR).

```bash
cp .env.example backend/.env       # optional: set RESOLVEAI_DEMO_PASSWORD
./run.sh                           # macOS / Linux  -> http://localhost:8000
```
```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1    # Windows
```

**Demo accounts** (demo mode only, created on first start): `admin@resolveai.demo`, `investigator@resolveai.demo`,
`reviewer@resolveai.demo`. The password is `RESOLVEAI_DEMO_PASSWORD`; if unset, a random one is written to
`backend/data/demo_credentials.txt`. No credential is hard-coded. In production (`RESOLVEAI_ENV=production`) demo mode,
self-registration and `/docs` are off and `RESOLVEAI_SECRET_KEY` is required.

Or manually, for development with hot reload:

**Windows PowerShell — terminal 1**

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Windows PowerShell — terminal 2**

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite development server proxies `/api` to port 8000.

**macOS/Linux:** activate the virtual environment with `source .venv/bin/activate` instead.

### Docker

```bash
cp .env.example .env    # set RESOLVEAI_SECRET_KEY and RESOLVEAI_DEMO_PASSWORD
docker compose up --build
```

> **First step after cloning:** run `npm install` in `frontend/` and commit the generated `package-lock.json`.
> The v1 lockfile was removed because v2 added test dependencies and it could not be regenerated offline;
> Docker and CI fall back to `npm install` until a lockfile is committed.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest -q   # 85 test functions (89 cases)
cd backend && python -m benchmark.evaluate                                # 60-scenario benchmark
cd frontend && npm test                                                    # Vitest + React Testing Library
cd frontend && npm run test:e2e                                            # Playwright (backend running, demo password set)
```

What was actually run during development, and what was not, is recorded in [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

### Benchmark (synthetic) — read the caveat

| Metric | Run 1 | Run 2 (after fixes) |
|---|---|---|
| Outcome agreement with labels (60 scenarios) | 57/60 | 60/60 |
| Complaint classification (4 paraphrases per family) | 57/60 | 60/60 |
| Unresolved-contradiction precision / recall (41 labelled) | 1.00 / 0.65 | 1.00 / 1.00 |
| Fact extraction precision / recall (48 facts) | 1.00 / 1.00 | 1.00 / 1.00 |
| Deterministic re-runs | 60/60 | 60/60 |
| Engine time per investigation (median, this sandbox) | < 1 ms | < 1 ms |

Run 1 found a real bug ("yet to **be** shipped" was not recognised; fixed, with a regression test) and seven labelling
errors on my side (ambiguity and *resolved* contradictions mislabelled as unresolved; corrected with a comment on each).
**The labels were written by the developer from the documented rules, so these figures measure consistency and robustness,
not real-world accuracy.** Details: [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Sample disputes (all fictional)

| ID | Scenario | Expected outcome |
|---|---|---|
| S1 | ₹45,000 laptop marked delivered, customer denies receipt, no OTP/signature/photo | `INSUFFICIENT_EVIDENCE`: requests OTP, signature, photo, courier report |
| S2 | Customer charged twice for a ₹18,999 phone | `REFUND_EXCESS_RECOMMENDED` (₹18,999) |
| S3 | Paid, seller says dispatched, no manifest or tracking | `SELLER_ACTION_REQUIRED` |
| S4 | Phone "cracked": customer and seller photos conflict, serial numbers differ | `ESCALATE_CONFLICTING_EVIDENCE` |
| S5 | Refund rejected on a 3-day rule; another clause allows 7 days | `ESCALATE_POLICY_CONFLICT` |

Each sample also supports what-if runs that change the outcome (see `docs/DEMO_SCRIPT.md`).

## Architecture

```mermaid
flowchart LR
  UI[React + TypeScript UI] -->|REST + bearer token| API[FastAPI: auth, RBAC, rate limits, headers]
  API --> SVC[service.py: case lifecycle, runs, simulations, review]
  API --> AN[analytics.py]
  API --> INT[integrations/: mock, Stripe/Razorpay test, webhook]
  SVC --> CO[coordinator.py]
  CO --> PA[Payment] & FA[Fulfilment] & PO[Policy] & CA[Consistency]
  CO --> EI[evidence_intel.py: provenance, duplicates, conflicts]
  SVC --> DOC[documents.py: PDF, OCR, TXT]
  SVC --> REP[report.py: PDF]
  SVC & AN & INT --> DB[(SQLite: migrations, hash-chained audit)]
```

Agent workflow, data model, security model and the PostgreSQL plan: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## API (selected)

Interactive docs at `http://localhost:8000/docs` (development only). All `/api` routes except health, login, register and
the signed webhook need `Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login` · `/register` · `/logout` · `/logout-all` · `/password` | Sessions |
| GET/PATCH | `/api/auth/me` | Profile |
| GET/POST/PATCH | `/api/users[/{id}]` · GET `/api/security/events` | Admin |
| GET | `/api/analytics?date_from&date_to&status&category&include_demo` | Dashboard metrics |
| GET/POST/PUT/DELETE | `/api/cases[/{id}]` · POST `/api/cases/{id}/assign` | Cases |
| POST | `/api/cases/{id}/documents` · GET `/documents/{did}/text` · `/file` | Evidence files |
| POST | `/api/cases/{id}/investigate` · `/evidence` · `/review` | Investigation and decision |
| POST | `/api/cases/{id}/whatif` · GET `/simulations` · POST `/simulations/compare` | What-if |
| GET | `/api/cases/{id}/audit` · `/audit/verify` · `/report.pdf` · `/export.json` | Audit and reporting |
| GET/PUT | `/api/integrations[/{name}]` · GET `/api/integrations/logs` | Integration settings |
| POST | `/api/cases/{id}/integrations/{name}/verify-payments` · `/track` | Read-only provider checks |
| POST | `/api/webhooks/evidence` | HMAC-signed evidence ingestion |

## Security

See [docs/SECURITY.md](docs/SECURITY.md) for the threat model, controls and what is out of scope.

## Known limitations

* The frontend was **not** type-checked or production-built during development (no npm registry access in the build
  sandbox). It was bundled with esbuild and ten pages/interactions were smoke-tested in headless Chromium against real API
  payloads, with four UI libraries stubbed. CI runs `tsc`, `vite build`, Vitest and Playwright.
* The 24 FastAPI route tests were written but not executed during development (FastAPI unavailable offline); the service
  layer they call is covered by 65 tests that did run.
* English keyword claim classification; simple numbered-clause policy parsing; five dispute types.
* No computer vision, forgery detection or identity verification.
* Single-instance rate limiting and SQLite. Not a multi-tenant SaaS.
* Stripe/Razorpay adapters unverified against the providers; no Shopify, Gmail or courier-API connectors.

## Roadmap

PostgreSQL + Alembic; shared rate-limit store; Shopify and courier connectors; Gmail complaint intake; multilingual
complaints; reviewer queues and SLAs; promoting document-level conflicts into decision rules; forensic metadata agents;
anchoring the audit-chain head externally; an independently labelled benchmark.

## Documentation

[ARCHITECTURE](docs/ARCHITECTURE.md) · [SECURITY](docs/SECURITY.md) · [INTEGRATIONS](docs/INTEGRATIONS.md) ·
[BENCHMARK](docs/BENCHMARK.md) · [TEST_REPORT](docs/TEST_REPORT.md) · [DEPLOYMENT](docs/DEPLOYMENT.md) ·
[PITCH](docs/PITCH.md) · [DEMO_SCRIPT](docs/DEMO_SCRIPT.md) · [CHANGELOG](CHANGELOG.md) · [CONTRIBUTING](CONTRIBUTING.md) ·
[PROJECT_REPORT](docs/PROJECT_REPORT.md) (describes v1.0)
