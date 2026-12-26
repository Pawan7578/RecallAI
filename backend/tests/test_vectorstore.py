import uuid

from app.services.chunking import chunk_segments
from app.services.transcription import to_chunk_segments
from app.services.vectorstore import RecallVectorStore, build_chunk_records
from tests.conftest import make_result
from tests.fakes import FakeEmbeddings
from app.services.transcription import normalize_segments


def _store():
    return RecallVectorStore(FakeEmbeddings(), collection_name=f"t_{uuid.uuid4().hex}")


def _records(tid, name="a.mp3"):
    segs = normalize_segments(make_result())
    return build_chunk_records(tid, name, "English", chunk_segments(to_chunk_segments(segs), 120, 160, 0.12))


def test_metadata_and_retrieval():
    st = _store()
    st.add_chunks(_records("T1"))
    hits = st.search("chlorophyll sunlight photosynthesis", k=3, threshold=0.2)
    assert hits and "Photosynthesis" in hits[0].text
    m = hits[0].metadata
    for key in ("transcript_id", "source_filename", "chunk_id", "start", "end", "language"):
        assert key in m
    assert m["end"] >= m["start"] and m["transcript_id"] == "T1"


def test_metadata_filtering_by_transcript():
    st = _store()
    st.add_chunks(_records("T1", "a.mp3"))
    st.add_chunks(_records("T2", "b.mp3"))
    only2 = st.search("tomato curry onions", k=5, threshold=0.0, transcript_ids=["T2"])
    assert only2 and {h.metadata["transcript_id"] for h in only2} == {"T2"}
    both = st.search("tomato curry onions", k=10, threshold=0.0, transcript_ids=["T1", "T2"])
    assert {h.metadata["transcript_id"] for h in both} == {"T1", "T2"}


def test_embeddings_not_regenerated():
    st = _store()
    recs = _records("T1")
    assert st.add_chunks(recs) == len(recs)
    calls = st.embeddings.doc_calls
    assert st.add_chunks(_records("T1")) == 0
    assert st.embeddings.doc_calls == calls


def test_threshold_filters_unrelated_and_delete():
    st = _store()
    st.add_chunks(_records("T1"))
    assert st.search("mortgage bank loan interest", k=5, threshold=0.3) == []
    st.delete_transcript("T1")
    assert st.count("T1") == 0
