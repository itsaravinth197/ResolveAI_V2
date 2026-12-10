> **Note:** this report describes ResolveAI **v1.0**. For v2.0 see the README, CHANGELOG and docs/TEST_REPORT.md.

---
title: "ResolveAI: Explainable Multi-Agent E-Commerce Dispute Investigation"
subtitle: "Project report"
---

# 1. Abstract

ResolveAI is a web application that investigates e-commerce disputes involving payments, deliveries and refunds. Instead of declaring the customer or the seller correct, it analyses the available evidence with five cooperating agents, identifies contradictions between statements, records and policy, requests the specific evidence that is missing, and produces a recommendation with its supporting and contradicting evidence, policy basis, evidence sufficiency and next action. A what-if simulator lets reviewers test how hypothetical evidence would change the outcome. Every action is recorded in a hash-chained audit log, and a PDF report summarises each case. Decisions are made by deterministic, rule-based code; an optional language model may rephrase the final summary but cannot alter any finding. The system is implemented as a FastAPI backend with SQLite storage and a React/TypeScript front end, and ships with five synthetic dispute scenarios and 37 automated backend tests.

# 2. Problem statement

E-commerce disputes require reviewers to reconcile fragmented information from customers, sellers, payment gateways, courier partners and company policies. These sources frequently conflict, evidence is often missing (for example, a courier marks a parcel delivered but holds no OTP, signature or photograph), and the reasoning behind a refund or rejection is rarely recorded in a form that can be audited. Manual handling is slow; automated systems that return a verdict without showing evidence risk confident but unjustified decisions.

The design principle that follows is that **when evidence is insufficient, the system must recognise this, explain what is missing, and identify what should happen next**, rather than choosing a side.

# 3. Proposed solution

ResolveAI treats a dispute as an investigation over structured evidence:

1. Collect: complaint, seller response, payment records, delivery record, policy text, uploaded documents.
2. Verify: payment and fulfilment records are checked by dedicated agents.
3. Interpret: the supplied policy is parsed into clauses and conditions are tested against case facts.
4. Compare: statements, records and documents are checked for contradictions and mapped to the claims they support or undermine.
5. Coordinate: the coordinator derives evidence requests, computes sufficiency, applies decision rules, reports agent disagreements and builds the evidence graph.
6. Review: a human approves, modifies, rejects or requests more evidence; the action is audited.

# 4. System architecture

| Layer | Implementation |
|---|---|
| Front end | React 18, TypeScript, Tailwind CSS, React Flow (graph), Recharts (dashboard), Lucide icons, Vite |
| API | FastAPI, Pydantic v2 validation |
| Domain | `coordinator.py`, `agents/*`, `claims.py`, `whatif.py`, `service.py` |
| Documents | PyMuPDF (PDF text), Pillow (images, EXIF), optional Tesseract OCR |
| Storage | SQLite (cases, documents, investigations, audit events) and file storage for uploads |
| Reports and exports | ReportLab PDF; versioned JSON case bundle export |
| Optional AI | Groq (OpenAI-compatible) for summary wording only |

The front end calls a REST API; in production the built UI is served by FastAPI itself.

# 5. Agent architecture

All agents consume the same structured case record and emit findings of the form *(id, kind, title, detail, severity, references, simulated)*, plus checks, missing-evidence codes, a **stance** toward the customer's claim (favours customer, favours seller, inconclusive, neutral) and a facts dictionary used by later agents.

| Agent | Responsibilities implemented |
|---|---|
| 1. Payment Verification | Gateway confirmation, pending/failed/reversed handling, order-reference mismatch, repeated transaction IDs, shared settlement IDs (duplicate record vs double charge), net-paid vs order amount, excess computation |
| 2. Fulfilment Verification | Dispatch evidence, delivery status, OTP/signature/photo proof, address match (pin code and token overlap), courier report findings, timeline anomalies (delivered before dispatch, no out-for-delivery scan, unusual hour), overdue dispatch |
| 3. Policy Interpretation | Parses numbered clauses; finds those relevant to the claim types; tests time windows, photo/video requirements, proof-of-delivery, duplicate verification, dispatch windows and courier investigation; flags conflicting windows and discretionary wording; honours reviewer rulings; cites clause text verbatim |
| 4. Evidence Consistency | Claim vs record, claim vs claim, claim vs policy contradictions; identifier, amount and date inconsistencies; serial-number mismatch; photo capture time vs delivery; document cross-checks; claim↔evidence links |
| 5. Investigation Coordinator | Runs agents in dependency order, selective re-runs on new evidence, evidence requests with reasons, sufficiency, decision rules per dispute type, disagreement reporting, graph and what-if diff |

**Why not an LLM-driven multi-agent system.** Critical checks (amounts, dates, clause conditions) must be repeatable and testable, and the product's claim is traceability. Agents are therefore deterministic. They are "agents" in the sense of specialised components with defined inputs, outputs and stances, coordinated by a supervisor that re-runs only what new evidence affects. LangGraph was evaluated and not adopted because the workflow is a fixed dependency order; the interface would allow migration if branching workflows are needed.

**Evidence requests.** Gaps found by any agent become requests drawn from a catalogue (`evidence_catalog.py`) that states who can supply the item and why it matters. Requests that the available evidence has already made moot (e.g. OTP requests once a courier reports delivery to another address) are removed.

**Evidence sufficiency.** For each dispute type there is a requirement list with critical and non-critical items. Coverage is satisfied ÷ total. The level is *Insufficient* if any critical requirement is unmet, *Sufficient with caveats* if only non-critical items are unmet or contradictions remain, otherwise *Sufficient*. This is a completeness checklist, not a probability of correctness, and does not measure authenticity.

# 6. Decision outcomes

| Dispute type | Outcomes the coordinator can recommend |
|---|---|
| Non-delivery | Refund recommended; Customer claim not supported; Insufficient evidence; Hold (payment unverified) |
| Duplicate payment | Refund of excess; No action (reversal found); Insufficient evidence (shared settlement, unconfirmed record, or single charge) |
| Non-dispatch | Seller must dispatch or refund; Claim not supported (dispatch found); Monitor; Hold |
| Damaged item | Replacement or refund; Escalate (conflicting evidence); Outside policy window; Insufficient evidence |
| Refund rejected | Rejection inconsistent with policy; Rejection consistent; Escalate (policy conflict); Insufficient evidence |

Every outcome is a recommendation requiring human review.

# 7. Database schema

* `cases(id, created_at, updated_at, title, category, status, review_status, data)`
* `documents(id, case_id, filename, kind, mime, size, sha256, stored_path, text, extracted, warnings, uploaded_at)`
* `investigations(id, case_id, created_at, simulated, label, trigger, outcome, sufficiency, result)`
* `audit_events(id, case_id, seq, ts, actor, event_type, payload, prev_hash, hash)`

Case status is derived: *awaiting evidence* (sufficiency Insufficient), *human review* (escalation or unresolved contradictions), *ready for reviewer* (otherwise), *reviewed* (after a human decision).

# 8. Audit trail

Each event stores `hash = SHA-256(prev_hash ‖ canonical JSON of the event)`. Verification recomputes the chain and additionally checks that the SHA-256 of each stored investigation result matches the hash recorded when it ran, and that each uploaded file matches the hash recorded at upload. **Limitation:** this demonstrates that records were not changed after being written. It does not prove that submitted evidence was authentic, and a party with full database write access could rewrite a consistent chain. External anchoring of the head hash is listed as future work. No blockchain is used.

# 9. What-if simulator

The simulator copies the case, appends hypothetical evidence flagged `simulated`, re-runs the affected agents, and compares with the recorded investigation: outcome, sufficiency, contradictions, evidence requests, agent findings and stances. Results are stored as simulations, shown with purple "Simulated" labels, listed separately in the PDF and logged as `SIMULATION_RUN`. They never modify the case's evidence or recommendation (verified by an automated test).

# 10. Technology stack and rationale

React/TypeScript for a maintainable UI; Tailwind for consistent styling; React Flow for an interactive graph; FastAPI/Pydantic for typed validation; SQLite for a zero-setup local MVP (PostgreSQL recommended for deployment); PyMuPDF and optional Tesseract for documents; ReportLab for PDFs; SHA-256 from the Python standard library for the audit chain.

# 11. Innovation and uniqueness

1. Uncertainty as a designed outcome with specific, reasoned evidence requests.
2. A what-if simulator integrated with the investigation, with strict separation from real evidence.
3. Agent stances and explicit reporting of disagreement.
4. Verbatim, never-invented policy citations with conflict detection and reviewer rulings.
5. A hash-chained audit trail that checks results and files, with honest scope.
6. Fully usable offline in deterministic mode; the LLM is optional and limited to wording.

# 12. Implementation methodology

Development proceeded in phases: architecture and data model; backend APIs and persistence; agents and orchestration; evidence processing and contradiction detection; front end; graph and simulator; audit and report; testing and fixes; documentation. Each phase was integrated and run before the next. Defects found by running the system included: unescaped markup and alphabetical agent ordering in the PDF, an SPA fallback returning HTML for unknown API paths, a policy agent that overstated eligibility before a required courier investigation, a what-if diff that hid payment-agent changes, and moot evidence requests after a courier finding. Each has a fix and, where practical, a test.

# 13. Installation

See `README.md`. In short: `./run.sh`, or run `uvicorn app.main:app` in `backend/` and `npm run dev` in `frontend/`. No API key is required.

# 14. API

See the table in `README.md` and the interactive documentation at `/docs` when the server is running.

# 15. Testing

| Suite | Scope |
|---|---|
| `tests/test_investigations.py` | Expected outcomes for the five samples; claim classification; evidence requests; what-if outcomes (OTP, other address, second settlement, reversal, dispatch proof, serial/courier evidence, policy rulings); same-settlement and unconfirmed-payment handling; no-policy behaviour; verbatim citations; selective re-runs; simulated-flag propagation; moot-request removal; diff completeness; robustness on near-empty input |
| `tests/test_api.py` | Full flow (load, investigate, simulate, add evidence, audit, review, PDF); simulation isolation; audit and stored-result tamper and sequence-gap detection; upload validation including malformed, empty, unsupported and oversized files; document identifier/amount cross-checks; create/edit/delete validation; dashboard computed from data; review precondition; portable case export and security headers |

All 37 backend tests pass in the development environment. The front end has no automated UI tests. A production frontend build could not be re-run in this packaging environment because the npm registry dependencies were not available; the existing frontend code was kept intentionally minimal. The optional Groq narration path was not exercised against the live service. No accuracy, performance or load measurements were made, and none are reported.

# 16. Known limitations

* English keyword-based claim classification; unusual phrasing may be unclassified, and the complaint type can be set manually.
* The policy parser understands numbered clauses and a defined set of conditions, not arbitrary legal language.
* Five dispute types; no partial refunds, multi-item orders or multi-party liability.
* No image analysis, forgery detection or identity verification; EXIF data can be altered.
* Requirement lists for sufficiency are this project's rules.
* No authentication or roles; reviewer names are self-declared. Baseline browser security headers, restricted default CORS methods/headers and bounded 10 MB uploads are included, but do not replace authentication or a security review.
* SQLite only; no live gateway or courier integrations; data is entered or uploaded. Docker packaging is provided, but the app remains a single-user workspace.
* The audit chain is tamper-evident, not tamper-proof. Sequence gaps, event hashes, stored result hashes and uploaded file hashes are checked; an attacker with full database access may still rewrite a complete chain.
* JSON case exports contain extracted document text and audit history; treat them as sensitive records.

# 17. Future enhancements

Gateway and courier API connectors; role-based review queues and approvals; multilingual complaint handling; LangGraph for branching workflows; forensic metadata agents (clearly labelled); learned policy-clause extraction validated against labelled data; PostgreSQL and deployment hardening; external anchoring of audit heads; automated UI tests.

# 18. Sample scenarios

| ID | Scenario | Expected outcome | Example what-if |
|---|---|---|---|
| S1 | Laptop (₹45,000) marked delivered, customer denies receipt, no recipient proof | Insufficient evidence; requests OTP, signature, photo, courier report | Courier OTP → claim not supported; delivered to different address → refund recommended |
| S2 | Duplicate payment (₹18,999) | Refund of excess ₹18,999 | Gateway reversal → no action needed |
| S3 | Paid, seller says dispatched, nothing on record | Seller must dispatch or refund | Dispatch manifest → claim not supported |
| S4 | Damaged phone; conflicting photos and serial numbers | Escalate: conflicting evidence | Courier condition note (damaged) plus serial match → replacement or refund |
| S5 | Refund rejected; 7-day and 3-day clauses | Escalate: policy conflict | Reviewer rules Clause 2.4 does not apply → rejection inconsistent with policy |

All data is fictional.


# 19. Added hardening and portability

The upgraded build adds bounded upload reads (10 MB maximum), baseline response security headers, no-store caching for API responses, narrower default CORS methods/headers, audit event sequence-gap checks, and a versioned JSON export for a case. The export includes the case record, extracted document text and metadata, investigation history, audit events, and the integrity verification result. A multi-stage Dockerfile and Docker Compose configuration package the frontend and backend together and persist data in a named volume. These improvements make the project easier to demonstrate and operate, but do not add authentication, roles, live third-party integrations, or a multi-tenant security boundary.
