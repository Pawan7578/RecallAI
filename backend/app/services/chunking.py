"""Sentence/timestamp-aware chunking: ~300-500 tokens per chunk with 10-15% overlap."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Chunk:
    index: int
    text: str
    start: float
    end: float
    token_estimate: int


def estimate_tokens(text: str) -> int:
    """Cheap multilingual token estimate (no tokenizer download needed)."""
    if not text.strip():
        return 0
    return max(int(len(text.split()) * 1.3), len(text) // 4, 1)


_SENTENCE_END = re.compile(r"(?<=[.!?\u0964\u0965])\s+")  # includes the Devanagari danda


def split_long_segment(seg: Segment, max_tokens: int) -> list[Segment]:
    """Split an over-long segment on sentence/word boundaries, interpolating timestamps."""
    if estimate_tokens(seg.text) <= max_tokens:
        return [seg]
    pieces: list[str] = []
    for sent in _SENTENCE_END.split(seg.text.strip()):
        if estimate_tokens(sent) <= max_tokens:
            pieces.append(sent)
        else:
            words = sent.split()
            step = max(1, int(max_tokens / 1.5))
            pieces += [" ".join(words[i : i + step]) for i in range(0, len(words), step)]
    total_chars = sum(len(p) for p in pieces) or 1
    span, cur, out = max(seg.end - seg.start, 0.0), seg.start, []
    for p in pieces:
        d = span * len(p) / total_chars
        out.append(Segment(cur, cur + d, p))
        cur += d
    return out


def _tail_overlap(group: list[tuple[Segment, int]], overlap_tokens: int) -> list[tuple[Segment, int]]:
    """Trailing sentences of a finished chunk that seed the next chunk."""
    taken: list[tuple[Segment, int]] = []
    acc = 0
    for seg, t in reversed(group):
        if acc >= overlap_tokens:
            break
        if acc + t > max(2 * overlap_tokens, 1):
            break
        taken.insert(0, (seg, t))
        acc += t
    return taken if len(taken) < len(group) else []


def chunk_segments(
    segments: list[Segment],
    target_tokens: int = 400,
    max_tokens: int = 500,
    overlap_ratio: float = 0.12,
) -> list[Chunk]:
    segs = [p for s in segments if s.text.strip() for p in split_long_segment(s, max_tokens)]
    overlap_tokens = int(target_tokens * overlap_ratio)
    groups: list[list[tuple[Segment, int]]] = []
    cur: list[tuple[Segment, int]] = []
    fresh = 0  # number of non-overlap segments at the end of `cur`

    def total(g: list[tuple[Segment, int]]) -> int:
        return sum(t for _, t in g)

    def close() -> None:
        nonlocal cur, fresh
        groups.append(cur)
        cur, fresh = _tail_overlap(cur, overlap_tokens), 0

    for seg in segs:
        t = estimate_tokens(seg.text)
        if total(cur) + t > max_tokens:
            if fresh:
                close()
            if total(cur) + t > max_tokens:  # overlap alone would overflow: drop it
                cur = []
        cur.append((seg, t))
        fresh += 1
        if total(cur) >= target_tokens:
            close()

    if fresh:
        new = cur[len(cur) - fresh :]
        # Merge a tiny trailing remainder into the previous chunk when it fits.
        if groups and total(new) < target_tokens * 0.3 and total(groups[-1]) + total(new) <= max_tokens:
            groups[-1].extend(new)
        else:
            groups.append(cur)

    return [
        Chunk(
            index=i,
            text=" ".join(s.text.strip() for s, _ in g),
            start=g[0][0].start,
            end=g[-1][0].end,
            token_estimate=total(g),
        )
        for i, g in enumerate(groups)
        if g
    ]
