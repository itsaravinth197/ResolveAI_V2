"""Rule-based extraction of claim types from free-text statements.

Deliberately transparent: every detected claim records the exact pattern that matched."""
from __future__ import annotations
import re

CLAIM_PATTERNS = {
    "refund_rejected": [r"refund.{0,25}(rejected|denied|declined|refused)", r"(rejected|denied|declined|refused).{0,25}(my )?(refund|return)",
                        r"return (request )?(was |has been )?(rejected|denied|declined)"],
    "duplicate_payment": [r"\b(twice|two times|double[- ]?(charged|debited|deducted|payment)|duplicate)\b", r"charged (me )?(two|2)\b",
                          r"(debited|deducted|charged).{0,20}(two|2) times"],
    "damaged": [r"\b(damag\w*|broken|cracked|shattered|defect\w*|scratch\w*|dent\w*|faulty|not (working|charging))\b"],
    "not_dispatched": [r"not (yet |been )?(shipped|dispatched)", r"(hasn'?t|has not|haven'?t|have not|yet to) (been |be )?(shipped|dispatched|ship|dispatch)",
                       r"still (in )?(processing|not shipped)", r"no (dispatch|shipment)", r"seller (has )?not (shipped|dispatched)"],
    "not_delivered": [r"(never|not|n't|haven'?t|have not|didn'?t|did not|yet to|no)\b.{0,30}\b(deliver\w*|receiv\w*|arriv\w*)", r"\bnot delivered\b",
                      r"never (came|arrived)"],
}
PRIORITY = ["refund_rejected", "duplicate_payment", "damaged", "not_dispatched", "not_delivered"]

SELLER_PATTERNS = {
    "delivered": [r"(successfully )?delivered", r"delivery (was )?(completed|successful)"],
    "dispatched": [r"(was |were |has been |have been )?(dispatched|shipped)"],
    "no_damage": [r"(intact|sealed|undamaged|no damage|not damaged|packed (properly|securely)|good condition)"],
    "rejected": [r"(reject|denied|declin|not eligible|ineligible|refus)\w*"],
    "already_refunded": [r"already (been )?(refunded|reversed)", r"(auto[- ])?reversed", r"refund (has been )?initiated"],
    "payment_single": [r"(only )?(one|single) (payment|transaction|charge)"],
}
SELLER_NEGATED = re.compile(r"(not|never|n't|yet to)\s+(\w+\s+){0,2}(deliver|dispatch|ship)", re.I)


def _match(patterns, text):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            return m.group(0)
    return None


def detect_claims(text: str, category: str = "auto"):
    found = []
    for ctype in PRIORITY:
        hit = _match(CLAIM_PATTERNS[ctype], text or "")
        if hit:
            found.append({"type": ctype, "matched": hit})
    types = [c["type"] for c in found]
    if category and category != "auto" and category in PRIORITY:
        primary = category
        if category not in types:
            found.insert(0, {"type": category, "matched": "(category selected by user)"})
    else:
        primary = types[0] if types else "unclassified"
    return primary, found


def detect_seller_claims(text: str):
    out = []
    t = text or ""
    for k, pats in SELLER_PATTERNS.items():
        hit = _match(pats, t)
        if hit:
            if k in ("delivered", "dispatched") and SELLER_NEGATED.search(t) and not re.search(r"(successfully|was|were|has been)\s+(delivered|dispatched|shipped)", t, re.I):
                continue
            out.append({"type": k, "matched": hit})
    return out
