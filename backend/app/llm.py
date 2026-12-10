"""Optional LLM narration (Groq, OpenAI-compatible). It only rewrites STRUCTURED findings as plain language.

It never changes an outcome, a contradiction or a policy citation. With no key the deterministic narrative is used."""
from __future__ import annotations
import json, os


def enabled() -> bool:
    return bool(os.getenv("GROQ_API_KEY"))


def deterministic(result: dict) -> str:
    rec = result["recommendation"]
    parts = [f"{rec['headline']}. {rec['rationale']}"]
    if result["contradictions"]:
        parts.append(f"{len(result['contradictions'])} contradiction(s) were found, {sum(1 for c in result['contradictions'] if c['resolution'] == 'unresolved')} unresolved.")
    if result["evidence_requests"]:
        parts.append("Evidence requested: " + ", ".join(r["title"] for r in result["evidence_requests"]) + ".")
    parts.append(f"Evidence sufficiency: {rec['sufficiency']['level']} ({rec['sufficiency']['coverage']} requirements met). Next: {rec['next_action']}")
    return " ".join(parts)


def narrate(result: dict) -> dict:
    base = dict(text=deterministic(result), source="rule-based template", note="Generated from structured findings without an LLM.")
    if not enabled():
        return base
    rec = result["recommendation"]
    payload = dict(outcome=rec["outcome"], rationale=rec["rationale"], supporting=[s["text"] for s in rec["supporting"]], contradicting=[s["text"] for s in rec["contradicting"]],
                   missing=[r["title"] for r in result["evidence_requests"]], sufficiency=rec["sufficiency"]["level"], next_action=rec["next_action"])
    try:
        import httpx  # imported lazily: narration is optional
        r = httpx.post(os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions", timeout=15,
                       headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
                       json=dict(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0.1, max_tokens=300,
                                 messages=[dict(role="system", content="You summarise e-commerce dispute findings for a reviewer in under 120 words. Use ONLY the facts in the JSON. Do not add facts, policy clauses or amounts. Do not declare either party guilty. Keep the stated uncertainty."),
                                           dict(role="user", content=json.dumps(payload))]))
        r.raise_for_status()
        return dict(text=r.json()["choices"][0]["message"]["content"].strip(), source="LLM (Groq) narration of structured findings",
                    note="Wording only. The outcome, contradictions and policy citations come from rule-based agents.")
    except Exception as ex:
        base["note"] = f"LLM narration unavailable ({type(ex).__name__}); showing the rule-based narrative."
        return base
