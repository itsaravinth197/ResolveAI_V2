# Architecture

## Layers and boundaries

| Layer | Modules | Responsibility |
|---|---|---|
| API | `main.py`, `logging_setup.py` | HTTP, authentication dependency, permission + case-level checks, rate limits, security headers, request logs. No business logic. |
| Auth | `auth.py`, `security.py` | Users, roles, permissions, sessions; scrypt hashing, HMAC tokens, webhook signatures, rate limiter. |
| Case service | `service.py` | Case lifecycle, investigation runs, selective re-runs, simulations, comparison, assignment, review. |
| Agent orchestration | `coordinator.py`, `agents/*` | Five agents, evidence requests, sufficiency, decision rules, explainability, graph, diff. |
| Evidence processing | `documents.py`, `evidence_intel.py`, `claims.py` | Extraction (PDF/OCR/TXT), facts with provenance, classification, duplicates, conflicts, claim detection. |
| Analytics & reporting | `analytics.py`, `report.py` | Metrics from stored rows; PDF report. |
| Integrations | `integrations/*`, `webhooks.py` | Adapter contract, mock + sandbox adapters, retry, sync log, signed ingestion. |
| Persistence | `db.py` | SQLite connection, versioned migrations, hash-chained audit. |

## Investigation workflow

```mermaid
sequenceDiagram
  participant U as Investigator
  participant S as service.py
  participant C as Coordinator
  participant P as Payment
  participant F as Fulfilment
  participant Po as Policy
  participant X as Consistency
  participant E as evidence_intel
  U->>S: investigate / add evidence / upload
  S->>C: case + documents (+ previous run for selective re-run)
  C->>C: detect claim types (recorded regex matches)
  C->>P: payment records
  C->>F: delivery, courier, proof flags
  P-->>C: facts, checks, findings, missing
  F-->>C: facts, checks, findings, missing
  C->>Po: policy text + facts
  Po-->>C: clause evaluations (verbatim citations)
  C->>X: statements + all facts + documents
  X-->>C: contradictions, claim map
  C->>E: documents
  E-->>C: provenance, duplicates, conflicts, missing documents
  C->>C: evidence requests, sufficiency, decision rules, explainability, graph
  C-->>S: structured result
  S->>S: store result + SHA-256 in audit chain
  S-->>U: recommendation (human decision required)
```

Deterministic verification (agents, rules) is separate from probabilistic interpretation: the only probabilistic
component is optional LLM narration of the final summary, which never feeds back into a decision.

## Data model (SQLite, schema version 3)

| Table | Purpose |
|---|---|
| `cases` | Case record (JSON), status, review status, `owner_id`, `assignee_id`, `is_demo` |
| `documents` | Uploads: hash, stored path, text, `extracted` (fields, facts with provenance, classification), warnings |
| `investigations` | Real runs and simulations (`simulated` flag, scenario name in `label`) |
| `audit_events` | Hash-chained events; investigation and simulation events record the result SHA-256 |
| `users`, `revoked_tokens`, `security_events` | Accounts, logout revocation, sign-in and admin events |
| `integration_settings`, `integration_logs` | Enabled flags and sync history |
| `schema_migrations` | Applied migration versions |

Indexes: cases(status, created_at, owner_id, assignee_id), integration_logs(integration, ts).

## PostgreSQL plan (not implemented)

The SQL is plain and parameterised, but SQLite-specific pieces exist: `INSERT OR IGNORE`, `PRAGMA table_info`,
`AUTOINCREMENT`, JSON stored as TEXT. The intended path is SQLAlchemy Core + Alembic, porting the three migrations,
using `JSONB` for case data and results, and moving the audit append into a serialisable transaction. It was not done in
v2 because it could not be tested in the development environment, and an untested database layer is worse than a tested
SQLite one.
