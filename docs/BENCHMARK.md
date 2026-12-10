# Benchmark

`backend/benchmark/` contains 60 fictional disputes (12 per dispute family) and an evaluator.

```bash
cd backend && python -m benchmark.evaluate     # writes benchmark/results/latest.json
```

## How it was built — and what that means

* Scenarios vary amounts, order/transaction/tracking IDs, complaint wording (four paraphrases per family), evidence and
  documents (invoices, statements, a wrong-order invoice, an inflated-amount invoice).
* **Expected outcomes were written by the developer from the documented decision rules**, before running the evaluator.
  The benchmark therefore measures internal consistency, robustness to paraphrase and data variation, extraction quality
  and determinism. **It does not measure real-world accuracy**, which needs disputes labelled independently by experienced
  reviewers.

## Results

Both runs are kept: `results/run1_before_fixes.json` and `results/latest.json`.

| Metric | Run 1 | Run 2 |
|---|---|---|
| Outcome agreement | 57/60 (0.95) | 60/60 |
| Complaint classification | 57/60 (0.95) | 60/60 |
| Unresolved contradiction: TP / FP / FN / TN | 13 / 0 / 7 / 21 | 13 / 0 / 0 / 28 |
| — precision / recall | 1.00 / 0.65 | 1.00 / 1.00 |
| Policy citation agreement | 60/60 | 60/60 |
| Fact extraction precision / recall (48 facts in invoices) | 1.00 / 1.00 | 1.00 / 1.00 |
| Identical re-runs | 60/60 | 60/60 |
| Engine time per investigation, median / p95 | under 1 ms / under 1 ms | under 1 ms / under 1 ms |

Timings are from the development sandbox, exclude HTTP and database time, and vary slightly between runs.

### What changed between runs

1. **Engine bug (fixed).** "Paid weeks ago but the item is *yet to be shipped*" was classified as `unclassified` because
   the non-dispatch pattern accepted "yet to (been) shipped" but not "yet to **be** shipped". Three scenarios failed.
   Fixed in `claims.py`; regression test `test_yet_to_be_shipped_is_non_dispatch`.
2. **Label errors (corrected, each with a comment in `scenarios.py`).** Seven scenarios were labelled "unresolved
   contradiction" wrongly:
   * shared settlement ID and unconfirmed second payment (4): the records are *ambiguous*; the engine correctly requests
     a settlement report or gateway confirmation instead of inventing a contradiction;
   * paid but not dispatched after the promised date (3): the seller-vs-record contradiction is detected and correctly
     *resolved* by the records, so it is not unresolved.

Perfect scores on a self-labelled set mostly show that the code does what its rules say. Treat them as a regression
baseline: `tests/test_benchmark.py` fails if any scenario changes outcome.
