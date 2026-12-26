"""RAGAS evaluation: baseline vs ONE modified variable (chunk size).

Usage:  python -m evaluation.run_eval --baseline-chunk 400 --modified-chunk 200
Requires: GEMINI_API_KEY, an eval dataset (build_dataset.py) and `pip install -r requirements-eval.txt`.
Everything except the chunk size is identical between the two runs. Results are measured, never hardcoded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import Transcript
from app.services import rag
from app.services.chunking import chunk_segments
from app.services.transcription import to_chunk_segments
from app.services.vectorstore import RecallVectorStore, build_chunk_records, get_embeddings
from evaluation.compare import METRICS, compare_runs


def build_store(name: str, chunk_target: int, transcripts: list[Transcript]) -> tuple[RecallVectorStore, int]:
    s = get_settings()
    store = RecallVectorStore(get_embeddings(), collection_name=f"eval_{name}", persist_directory=str(s.eval_dir / "chroma"))
    total = 0
    for t in transcripts:
        chunks = chunk_segments(to_chunk_segments(t.segments), chunk_target, round(chunk_target * 1.25), s.chunk_overlap_ratio)
        total += len(chunks)
        store.add_chunks(build_chunk_records(t.id, t.filename, t.language, chunks))
    return store, total


def ragas_scores(rows: list[dict]) -> tuple[dict, list[dict]]:
    from langchain_google_genai import ChatGoogleGenerativeAI
    from ragas import EvaluationDataset, SingleTurnSample, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy
    from ragas.run_config import RunConfig

    s = get_settings()
    llm = LangchainLLMWrapper(ChatGoogleGenerativeAI(model=s.gemini_model, google_api_key=s.gemini_api_key, temperature=0))
    emb = LangchainEmbeddingsWrapper(get_embeddings())
    ds = EvaluationDataset(samples=[
        SingleTurnSample(user_input=r["question"], retrieved_contexts=r["contexts"] or ["(nothing retrieved)"], response=r["answer"], reference=r["ground_truth"])
        for r in rows
    ])
    result = evaluate(ds, metrics=[Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(), LLMContextRecall()],
                      llm=llm, embeddings=emb, run_config=RunConfig(max_workers=4, timeout=240))
    df = result.to_pandas()
    colmap = {"faithfulness": "faithfulness", "answer_relevancy": "relevancy", "context_precision": "precision", "context_recall": "recall"}
    metrics, per_col = {}, {}
    for key, needle in colmap.items():
        col = next((c for c in df.columns if needle in c.lower()), None)
        if col is None:
            metrics[key] = None
            continue
        vals = [None if (v is None or (isinstance(v, float) and math.isnan(v))) else float(v) for v in df[col].tolist()]
        ok = [v for v in vals if v is not None]
        metrics[key] = round(sum(ok) / len(ok), 4) if ok else None
        per_col[key] = vals
    per_sample = [{k: per_col[k][i] for k in per_col} for i in range(len(rows))]
    return metrics, per_sample


def run_config(name: str, chunk_target: int, dataset: dict, transcripts: list[Transcript], top_k: int, threshold: float) -> dict:
    store, n_chunks = build_store(name, chunk_target, transcripts)
    rows, fallbacks = [], 0
    for i, smp in enumerate(dataset["samples"], 1):
        res = rag.answer_question(smp["question"], store, top_k=top_k, threshold=threshold)
        fallbacks += 0 if res["grounded"] else 1
        rows.append({"question": smp["question"], "ground_truth": smp["ground_truth"], "answer": res["answer"], "contexts": res["contexts"], "grounded": res["grounded"]})
        print(f"  [{name}] {i}/{len(dataset['samples'])} answered (grounded={res['grounded']})")
    metrics, per_sample = ragas_scores(rows)
    for r, ps in zip(rows, per_sample):
        r["scores"] = ps
    s = get_settings()
    return {
        "status": "measured", "name": name, "timestamp": datetime.now(timezone.utc).isoformat(),
        "config": {"chunk_target_tokens": chunk_target, "chunk_max_tokens": round(chunk_target * 1.25), "chunk_overlap_ratio": s.chunk_overlap_ratio,
                   "embedding_model": s.embedding_model, "llm": s.gemini_model, "top_k": top_k, "relevance_threshold": threshold},
        "n_samples": len(rows), "n_chunks": n_chunks, "fallback_count": fallbacks, "metrics": metrics, "samples": rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline-chunk", type=int, default=400)
    ap.add_argument("--modified-chunk", type=int, default=200)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--threshold", type=float, default=None)
    args = ap.parse_args()
    s = get_settings()
    threshold = s.relevance_threshold if args.threshold is None else args.threshold
    ds_path = s.eval_dir / "eval_dataset.json"
    if not s.gemini_api_key or not ds_path.exists():
        print("PENDING: need GEMINI_API_KEY and an eval dataset (python -m evaluation.build_dataset). Nothing was measured.", file=sys.stderr)
        return 2
    dataset = json.loads(ds_path.read_text(encoding="utf-8"))
    ids = sorted({x["transcript_id"] for x in dataset["samples"]})
    with SessionLocal() as db:
        transcripts = list(db.scalars(select(Transcript).where(Transcript.id.in_(ids), Transcript.status == "ready")))
    if len(transcripts) != len(ids):
        print("Some transcripts used by the dataset no longer exist; rebuild the dataset.", file=sys.stderr)
        return 1
    out_dir = s.eval_dir / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(ds_path.read_bytes()).hexdigest()[:16]
    runs = {}
    for name, chunk in (("baseline", args.baseline_chunk), ("modified", args.modified_chunk)):
        print(f"Running {name} (chunk_target_tokens={chunk}) ...")
        runs[name] = run_config(name, chunk, dataset, transcripts, args.top_k, threshold)
        runs[name]["dataset_sha256"] = digest
        (out_dir / f"{name}.json").write_text(json.dumps(runs[name], ensure_ascii=False, indent=2), encoding="utf-8")
    cmp = compare_runs(runs["baseline"], runs["modified"], "chunk_target_tokens")
    (out_dir / "comparison.json").write_text(json.dumps(cmp, indent=2), encoding="utf-8")
    print(json.dumps({"baseline": runs["baseline"]["metrics"], "modified": runs["modified"]["metrics"], "delta": cmp["delta"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
