"""Pure comparison of two measured runs (kept separate so it is unit-testable)."""
from __future__ import annotations

METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


def compare_runs(baseline: dict, modified: dict, changed_variable: str) -> dict:
    delta = {}
    for m in METRICS:
        b, mo = baseline["metrics"].get(m), modified["metrics"].get(m)
        delta[m] = None if b is None or mo is None else round(mo - b, 4)
    return {
        "status": "measured",
        "changed_variable": changed_variable,
        "baseline_value": baseline["config"].get(changed_variable),
        "modified_value": modified["config"].get(changed_variable),
        "delta": delta,
        "note": "Delta = modified - baseline. Scores are RAGAS means over the same dataset; LLM-judged metrics carry run-to-run noise.",
    }
