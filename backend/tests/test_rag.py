import uuid

import pytest

from app.services import rag
from app.services.chunking import chunk_segments
from app.services.transcription import normalize_segments, to_chunk_segments
from app.services.vectorstore import RecallVectorStore, build_chunk_records
from tests.conftest import make_result
from tests.fakes import FakeEmbeddings


@pytest.fixture()
def store():
    st = RecallVectorStore(FakeEmbeddings(), collection_name=f"r_{uuid.uuid4().hex}")
    segs = normalize_segments(make_result())
    st.add_chunks(build_chunk_records("T1", "lecture.mp3", "English", chunk_segments(to_chunk_segments(segs), 120, 160, 0.12)))
    return st


def test_weak_retrieval_returns_fallback_without_calling_llm(store):
    def boom(*a, **k):
        raise AssertionError("LLM must not be called when retrieval is weak")

    res = rag.answer_question("mortgage loan bank interest", store, threshold=0.3, generate=boom)
    assert res["answer"] == rag.FALLBACK and res["grounded"] is False and res["citations"] == []


def test_grounded_answer_has_timestamp_citations(store):
    res = rag.answer_question("How does photosynthesis use chlorophyll and sunlight?", store, threshold=0.3, generate=lambda p, system=None: "Chlorophyll absorbs sunlight [1].")
    assert res["grounded"] and res["citations"]
    c = res["citations"][0]
    assert c.index == 1 and c.end >= c.start and c.filename == "lecture.mp3"


def test_model_declining_is_treated_as_fallback(store):
    res = rag.answer_question("How does photosynthesis work?", store, threshold=0.3, generate=lambda p, system=None: rag.FALLBACK)
    assert res["grounded"] is False and res["citations"] == []


def test_prompt_contains_only_retrieved_context(store):
    seen = {}
    rag.answer_question("tomato curry onions", store, threshold=0.3, generate=lambda p, system=None: seen.setdefault("p", p) and "ok [1]")
    assert "[1]" in seen["p"] and "tomato" in seen["p"].lower()
