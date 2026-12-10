# ResolveAI — hackathon pitch

**Positioning.** An explainable multi-agent AI platform for evidence-based dispute investigation and resolution.

**Problem.** Payment, delivery and refund disputes involve five parties that disagree — customer, seller, gateway, courier,
policy — and the proof that would settle them is often missing. Manual review is slow and inconsistent. Chatbots answer
confidently without evidence and leave no trail an auditor can check.

**Why existing approaches fall short.** Ticketing tools store disputes but do not investigate them. Rule engines decide
but cannot explain cross-document conflicts. LLM agents explain fluently but can invent facts and are hard to audit.

**Our solution.** Five agents investigate; a coordinator decides by explicit rules and shows its work.
1. *Multi-agent investigation* — Payment, Fulfilment, Policy, Evidence Consistency, Coordinator.
2. *Cross-document contradictions* — invoice vs order, statement vs payment, tracking vs courier, claim vs record.
3. *Explainability* — per agent: evidence examined, rules passed/failed, missing information, confidence label.
4. *What-if simulation* — save named hypotheses, compare four side by side; the real case never changes.
5. *Provenance* — every fact cites document, page and line.
6. *Human in the loop* — role-based sign-in; decisions recorded under the reviewer's identity in a hash-chained log.

**Technical depth.** FastAPI + React/TypeScript; deterministic agents with selective re-runs; stdlib scrypt + HMAC auth
with RBAC and case-level access; versioned migrations; signed webhooks; adapter layer with retry and sync logs;
60-scenario benchmark; 85 backend test functions.

**Business value.** Fewer escalations decided on incomplete evidence, consistent outcomes across reviewers, a report and
export suitable for record keeping, and a clear request list that shortens back-and-forth with sellers and couriers.

**Honest limits.** Synthetic data; self-labelled benchmark (consistency, not real-world accuracy); English-only claim
detection; payment sandboxes untested against real providers; SQLite; no computer vision.

**Next.** PostgreSQL, courier and Shopify connectors, an independently labelled dataset, multilingual intake.
