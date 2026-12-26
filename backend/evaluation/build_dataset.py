"""Build the 30-sample evaluation set from REAL uploaded transcripts.

Questions and ground truths are LLM-drafted from sampled transcript chunks, so review them
manually before trusting the scores. Usage:  python -m evaluation.build_dataset --samples 30
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone

from pydantic import BaseModel
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import Transcript
from app.services import llm
from app.services.chunking import chunk_segments
from app.services.transcription import to_chunk_segments


class QAItem(BaseModel):
    question: str
    ground_truth: str


PROMPT = """From the transcript passage below, write ONE question and its ground-truth answer.
- The question must be self-contained (no "in the passage"/"the speaker") and answerable ONLY from this passage.
- The ground_truth must be a complete, factual answer using only information in the passage.
- Write both in the language of the passage.

PASSAGE:
{passage}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    s = get_settings()
    init_db()
    with SessionLocal() as db:
        transcripts = db.scalars(select(Transcript).where(Transcript.status == "ready")).all()
    pools = {}
    for t in transcripts:
        chunks = chunk_segments(to_chunk_segments(t.segments), s.chunk_target_tokens, s.chunk_max_tokens, s.chunk_overlap_ratio)
        pools[t.id] = (t, [c for c in chunks if c.token_estimate >= 80])
    available = sum(len(v[1]) for v in pools.values())
    if available < args.samples:
        print(f"Only {available} usable chunks across {len(pools)} transcript(s); need {args.samples}. Upload more/longer recordings.", file=sys.stderr)
        return 1
    rng = random.Random(args.seed)
    for _, chunks in pools.values():
        rng.shuffle(chunks)
    picked, ids = [], list(pools)
    while len(picked) < args.samples:  # round-robin so every recording contributes
        for tid in ids:
            t, chunks = pools[tid]
            if chunks and len(picked) < args.samples:
                picked.append((t, chunks.pop()))
    samples = []
    for n, (t, c) in enumerate(picked, 1):
        qa = llm.generate_json(PROMPT.format(passage=c.text), QAItem, temperature=0.3)
        samples.append({"question": qa.question, "ground_truth": qa.ground_truth, "transcript_id": t.id, "filename": t.filename, "source_start": c.start, "source_chunk": c.text})
        print(f"[{n}/{args.samples}] {qa.question}")
    out = s.eval_dir / "eval_dataset.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": f"LLM-drafted ({s.gemini_model}) from {len(pools)} uploaded transcript(s); review manually",
        "samples": samples,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(samples)} samples to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
