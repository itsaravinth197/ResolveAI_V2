# Changelog

## 2.0.0 — 2026-12-10

### Added
- Authentication: registration, sign-in/out, sign out everywhere, password change; scrypt hashes; HMAC-signed expiring tokens.
- Roles (admin, investigator, reviewer), route permissions, case-level access, case assignment, security event log.
- Rate limiting, CSP and security headers, magic-byte upload validation, attachment-only downloads.
- Evidence intelligence: facts with document/page/line provenance, document type suggestion, exact and near-duplicate
  detection, statement and tracking conflicts, expected-document checklist, provenance on agent contradictions.
- Per-agent explainability (inputs, evidence examined, rules, findings, missing, confidence label, human review).
- Evidence graph: customer, seller, order and document-conflict nodes; click-to-inspect panel.
- Named, saved what-if scenarios and side-by-side comparison; simulation results covered by the audit chain.
- Analytics API and dashboard with filters, trends, outcomes, decision time, sources, workload, agent performance.
- Integrations: mock gateway/courier, Stripe and Razorpay test-mode adapters (unverified), signed evidence webhook,
  retry with backoff, sync log, admin enable/disable.
- Versioned schema migrations, structured JSON request logs, `X-Request-ID`.
- Pages: login/registration, integrations, users, profile; dark theme; toasts.
- 60-scenario benchmark and evaluator; 52 new backend test functions (85 total); Vitest and Playwright suites; GitHub Actions CI; `run.ps1`.

### Changed
- All API routes except health, auth and webhook require a token. Review decisions use the signed-in identity.
- Uploads whose content does not match the extension are rejected (400) instead of stored with a warning.
- Report and export downloads are fetched with the token. Case export format version is now 2.
- `pypdf` fallback when PyMuPDF is unavailable; `httpx` imported lazily; pytest moved to `requirements-dev.txt`.

### Fixed
- Uploaded files were left on disk after case deletion.
- "Yet to be shipped/dispatched" complaints were not classified as non-dispatch.

### Removed
- Stale `frontend/package-lock.json` (regenerate with `npm install` and commit).

## 1.0.0
Initial release: five agents, evidence requests, contradictions, what-if simulator, evidence graph, audit chain, PDF report.
