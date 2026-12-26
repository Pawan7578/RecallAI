"""Read measured RAG evaluation artifacts. Never fabricates numbers: missing files => 'pending'."""
from __future__ import annotations

import json
from pathlib import Path

from app.config import get_settings


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_evaluation() -> dict:
    d = get_settings().eval_dir
    dataset = _load(d / "eval_dataset.json")
    runs = {n: _load(d / "results" / f"{n}.json") for n in ("baseline", "modified")}
    comparison = _load(d / "results" / "comparison.json")
    measured = all(runs.values()) and comparison is not None
    if measured:
        status, reason = "measured", None
    elif not dataset:
        status, reason = "pending", "No evaluation dataset yet. Upload recordings, then run: python -m evaluation.build_dataset"
    else:
        status, reason = "pending", "Dataset exists but the evaluation has not been run. Run: python -m evaluation.run_eval"
    return {
        "status": status,
        "reason": reason,
        "dataset": {"samples": len(dataset["samples"]), "created_at": dataset.get("created_at"), "source": dataset.get("source")} if dataset else None,
        "baseline": runs["baseline"],
        "modified": runs["modified"],
        "comparison": comparison,
    }
