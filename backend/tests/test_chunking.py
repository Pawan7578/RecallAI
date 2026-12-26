from app.services.chunking import Segment, chunk_segments, estimate_tokens, split_long_segment


def make_segments(n=120, words=22):
    return [Segment(i * 6.0, i * 6.0 + 5.5, " ".join(f"w{i}x{j}" for j in range(words)) + ".") for i in range(n)]


def test_chunk_sizes_within_bounds():
    chunks = chunk_segments(make_segments(), 400, 500, 0.12)
    assert len(chunks) > 3
    assert all(c.token_estimate <= 500 for c in chunks)
    assert all(c.token_estimate >= 300 for c in chunks[:-1])


def test_timestamps_are_ordered_and_preserved():
    segs = make_segments()
    chunks = chunk_segments(segs)
    assert chunks[0].start == segs[0].start
    assert chunks[-1].end == segs[-1].end
    assert all(c.end >= c.start for c in chunks)
    assert all(b.start >= a.start for a, b in zip(chunks, chunks[1:]))


def test_overlap_between_neighbours():
    chunks = chunk_segments(make_segments())
    for a, b in zip(chunks, chunks[1:]):
        assert b.start < a.end, "next chunk must begin inside the previous one (overlap)"
        shared = set(a.text.split()) & set(b.text.split())
        assert 0 < len(shared) * 1.3 <= 0.25 * 500


def test_no_content_lost():
    segs = make_segments()
    joined = " ".join(c.text for c in chunk_segments(segs))
    assert all(s.text in joined for s in segs)


def test_long_segment_is_split_with_interpolated_times():
    seg = Segment(10.0, 70.0, ("This is a sentence with several words in it. " * 120).strip())
    parts = split_long_segment(seg, 100)
    assert len(parts) > 1 and all(estimate_tokens(p.text) <= 100 for p in parts)
    assert parts[0].start == 10.0 and abs(parts[-1].end - 70.0) < 1e-6


def test_empty_input():
    assert chunk_segments([]) == []
    assert chunk_segments([Segment(0, 1, "  ")]) == []
