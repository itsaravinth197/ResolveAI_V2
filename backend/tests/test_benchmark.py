"""Guards the benchmark: 60 scenarios build, and the engine still agrees with every label (regression check)."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from benchmark.scenarios import build
from benchmark import evaluate


def test_benchmark_has_at_least_50_unique_scenarios():
    sc = build()
    assert len(sc) >= 50 and len({s["id"] for s in sc}) == len(sc)


def test_benchmark_regression():
    r = evaluate.run()
    assert r["mismatches"] == [], r["mismatches"]
    assert r["determinism"]["identical_reruns"] == r["scenarios"]
