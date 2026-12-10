"""Run the benchmark and write results to benchmark/results/.

    cd backend && python -m benchmark.evaluate

Reports: outcome agreement with the hand-written labels, complaint classification, unresolved-contradiction
precision/recall, policy-citation agreement, document fact extraction precision/recall, run-to-run determinism and
processing time. See benchmark/scenarios.py for how labels were produced and what the numbers do (not) mean."""
from __future__ import annotations
import hashlib, json, statistics, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import coordinator, documents  # noqa: E402
from app.util import canonical  # noqa: E402
from benchmark.scenarios import build  # noqa: E402

VOLATILE = {"generated_at", "total_ms", "duration_ms"}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_strip(x) for x in o]
    return o


def _docs(sc):
    out = []
    for n, d in enumerate(sc["documents"]):
        p = documents.process_upload(d["filename"], d["text"].encode())
        did = f"DOC-{sc['id']}-{n}"
        for f in p["extracted"]["facts"]:
            f["source"]["document_id"] = did
        out.append(dict(id=did, filename=d["filename"], kind=d["kind"], text=p["text"], extracted=p["extracted"],
                        sha256=hashlib.sha256(d["text"].encode()).hexdigest()))
    return out


def run():
    scen = build()
    rows, times = [], []
    tp = fp = fn = tn = 0
    ex_tp = ex_fp = ex_fn = 0
    deterministic = 0
    for sc in scen:
        for i, e in enumerate(sc["case"].get("evidence", [])):
            e["id"] = e.get("id") or f"EV-{i}"
        docs = _docs(sc)
        t0 = time.perf_counter()
        r = coordinator.investigate(sc["case"], docs)
        times.append((time.perf_counter() - t0) * 1000)
        r2 = coordinator.investigate(sc["case"], docs)
        deterministic += canonical(_strip(r)) == canonical(_strip(r2))
        exp = sc["expected"]
        got_unres = any(c["resolution"] == "unresolved" for c in r["contradictions"])
        if exp["unresolved_contradiction"] is not None:
            if exp["unresolved_contradiction"] and got_unres: tp += 1
            elif exp["unresolved_contradiction"]: fn += 1
            elif got_unres: fp += 1
            else: tn += 1
        for spec, d in zip(sc["documents"], docs):
            want = spec.get("expected_facts") or set()
            got = {(f["type"], f["normalized"]) for f in d["extracted"]["facts"] if f["type"] in {t for t, _ in want}}
            ex_tp += len(want & got); ex_fp += len(got - want); ex_fn += len(want - got)
        rec = r["recommendation"]
        rows.append(dict(id=sc["id"], family=sc["family"], description=sc["description"], expected=exp["outcome"], got=rec["outcome"],
                         outcome_ok=rec["outcome"] == exp["outcome"], primary_ok=r["primary_claim"] == exp["primary"], primary=r["primary_claim"],
                         unresolved_expected=exp["unresolved_contradiction"], unresolved_got=got_unres,
                         policy_ok=bool(rec["policy_basis"]) == exp["policy_cited"]))
    fam = defaultdict(lambda: [0, 0])
    for x in rows:
        fam[x["family"]][0] += x["outcome_ok"]; fam[x["family"]][1] += 1
    pr = lambda a, b: round(a / b, 3) if b else None
    srt = sorted(times)
    res = dict(
        scenarios=len(rows),
        outcome_agreement=pr(sum(x["outcome_ok"] for x in rows), len(rows)),
        outcome_agreement_by_family={k: dict(correct=v[0], total=v[1], rate=pr(*v)) for k, v in sorted(fam.items())},
        complaint_classification_accuracy=pr(sum(x["primary_ok"] for x in rows), len(rows)),
        unresolved_contradiction=dict(labelled=tp + fp + fn + tn, tp=tp, fp=fp, fn=fn, tn=tn, precision=pr(tp, tp + fp), recall=pr(tp, tp + fn)),
        policy_citation_agreement=pr(sum(x["policy_ok"] for x in rows), len(rows)),
        fact_extraction=dict(tp=ex_tp, fp=ex_fp, fn=ex_fn, precision=pr(ex_tp, ex_tp + ex_fp), recall=pr(ex_tp, ex_tp + ex_fn)),
        determinism=dict(identical_reruns=deterministic, total=len(rows)),
        processing_ms=dict(median=round(statistics.median(times), 2), p95=round(srt[int(0.95 * (len(srt) - 1))], 2), max=round(max(times), 2)),
        mismatches=[x for x in rows if not (x["outcome_ok"] and x["primary_ok"] and x["policy_ok"])],
        caveat=("Labels were written by the developer from the documented decision rules, so agreement measures internal "
                "consistency and robustness to paraphrase and data variation, not real-world accuracy. Synthetic data only."))
    out = Path(__file__).resolve().parent / "results"; out.mkdir(exist_ok=True)
    (out / "latest.json").write_text(json.dumps(dict(summary=res, rows=rows), indent=2))
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k != "mismatches"}, indent=2))
    print(f"\n{len(r['mismatches'])} mismatching scenario(s):")
    for m in r["mismatches"]:
        print(f"  {m['id']} [{m['description']}] expected {m['expected']} got {m['got']} (primary {m['primary']}, policy_ok {m['policy_ok']})")
