"""Grounded question answering: retrieve -> threshold gate -> Gemini -> cited answer."""
from __future__ import annotations

import re
from typing import Callable, Optional

from app.config import get_settings
from app.schemas import Citation
from app.services import llm
from app.services.timeutil import fmt_ts
from app.services.vectorstore import RecallVectorStore, Retrieved

FALLBACK = "I couldn't find this information in the available sources."

SYSTEM = f"""You are RecallAI, an assistant that answers questions about audio recordings using ONLY the numbered transcript excerpts provided.
Rules:
1. Use only facts stated in the excerpts. Never use outside knowledge or guess.
2. If the excerpts do not clearly contain the answer, reply with exactly: {FALLBACK}
3. Cite the supporting excerpts inline as [1], [2] after each claim.
4. Answer in the same language as the question. Be concise and precise."""


def to_citation(i: int, r: Retrieved) -> Citation:
    m = r.metadata
    return Citation(
        index=i,
        transcript_id=m.get("transcript_id", ""),
        filename=m.get("source_filename", ""),
        start=float(m.get("start", 0.0)),
        end=float(m.get("end", 0.0)),
        text=r.text,
        score=r.score,
        language=m.get("language"),
    )


def build_prompt(question: str, retrieved: list[Retrieved]) -> str:
    ctx = "\n\n".join(
        f"[{i}] ({r.metadata.get('source_filename')}, {fmt_ts(r.metadata.get('start', 0))}-{fmt_ts(r.metadata.get('end', 0))})\n{r.text}"
        for i, r in enumerate(retrieved, 1)
    )
    return f"Transcript excerpts:\n\n{ctx}\n\nQuestion: {question}\n\nAnswer:"


def _finalize_answer(answer: str, retrieved: list[Retrieved]) -> dict:
    if not answer or answer.strip().startswith(FALLBACK[:30]):
        return {"answer": FALLBACK, "grounded": False, "citations": [], "contexts": [r.text for r in retrieved]}

    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer) if 1 <= int(n) <= len(retrieved)})
    picks = cited or list(range(1, len(retrieved) + 1))
    return {
        "answer": answer,
        "grounded": True,
        "citations": [to_citation(i, retrieved[i - 1]) for i in picks],
        "contexts": [r.text for r in retrieved],
    }


def answer_question(
    question: str,
    store: RecallVectorStore,
    transcript_ids: Optional[list[str]] = None,
    top_k: Optional[int] = None,
    threshold: Optional[float] = None,
    generate: Optional[Callable[..., str]] = None,
) -> dict:
    s = get_settings()
    thr = s.relevance_threshold if threshold is None else threshold
    retrieved = store.search(question, k=top_k or s.retrieval_top_k, threshold=thr, transcript_ids=transcript_ids)

    # Weak retrieval => never call the LLM, never guess.
    if not retrieved:
        return {"answer": FALLBACK, "grounded": False, "citations": [], "contexts": []}

    answer = (generate or llm.generate_text)(build_prompt(question, retrieved), system=SYSTEM)
    return _finalize_answer(answer, retrieved)


def answer_question_stream(
    question: str,
    store: RecallVectorStore,
    transcript_ids: Optional[list[str]] = None,
    top_k: Optional[int] = None,
    threshold: Optional[float] = None,
):
    """Yield NDJSON-ready event dicts: delta chunks followed by the final grounded response."""
    s = get_settings()
    thr = s.relevance_threshold if threshold is None else threshold
    retrieved = store.search(question, k=top_k or s.retrieval_top_k, threshold=thr, transcript_ids=transcript_ids)

    if not retrieved:
        yield {"type": "done", "answer": FALLBACK, "grounded": False, "citations": []}
        return

    parts: list[str] = []
    for delta in llm.generate_text_stream(build_prompt(question, retrieved), system=SYSTEM):
        parts.append(delta)
        yield {"type": "delta", "text": delta}

    final = _finalize_answer("".join(parts).strip(), retrieved)
    yield {
        "type": "done",
        "answer": final["answer"],
        "grounded": final["grounded"],
        "citations": [c.model_dump() for c in final["citations"]],
    }
