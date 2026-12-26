import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="recallai-test-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_tmp}/test.db", CHROMA_DIR=f"{_tmp}/chroma", UPLOAD_DIR=f"{_tmp}/uploads",
    EVAL_DIR=f"{_tmp}/eval", GEMINI_API_KEY="test-key", MAX_UPLOAD_MB="1", RELEVANCE_THRESHOLD="0.3",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.schemas import RawSegment, TranscriptionResult  # noqa: E402
from app.services import ingest, vectorstore  # noqa: E402
from app.services.transcription import normalize_segments  # noqa: E402
from tests.fakes import FakeEmbeddings  # noqa: E402

PLANT = "Photosynthesis lets green plants convert sunlight water and carbon dioxide into glucose using chlorophyll inside the chloroplast"
COOK = "To make a good tomato curry first fry the onions with cumin seeds then add ginger garlic and simmer the tomatoes slowly"


def make_result(n: int = 60) -> TranscriptionResult:
    segs = []
    for i in range(n):
        base = PLANT if i < n // 2 else COOK
        segs.append(RawSegment(start=f"{(i * 5) // 60:02d}:{(i * 5) % 60:02d}", end=f"{(i * 5 + 4) // 60:02d}:{(i * 5 + 4) % 60:02d}", text=f"{base} part {i}."))
    return TranscriptionResult(language="English", language_code="en", segments=segs)


@pytest.fixture()
def fake_emb(monkeypatch):
    emb = FakeEmbeddings()
    monkeypatch.setattr(vectorstore, "get_embeddings", lambda: emb)
    vectorstore.get_store.cache_clear()
    yield emb
    vectorstore.get_store.cache_clear()


@pytest.fixture()
def client(fake_emb, monkeypatch):
    def fake_transcribe(path, mime):
        res = make_result()
        return res, normalize_segments(res)

    monkeypatch.setattr(ingest, "transcribe_audio", fake_transcribe)
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def ready_id(client):
    r = client.post("/api/v1/ingest", files={"file": ("lecture.mp3", b"ID3" + b"0" * 2048, "audio/mpeg")})
    assert r.status_code == 202, r.text
    return r.json()["id"]
