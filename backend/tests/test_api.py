from app.schemas import ActionItem, QuizQuestion, QuizResult, ReportResult, SummaryResult, TimedItem, Topic
from app.services import features, llm, rag


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"


def test_rejects_unsupported_type(client):
    r = client.post("/api/v1/ingest", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_type"


def test_rejects_oversized_and_empty(client):
    big = client.post("/api/v1/ingest", files={"file": ("a.mp3", b"0" * (2 * 1024 * 1024), "audio/mpeg")})
    assert big.status_code == 413
    empty = client.post("/api/v1/ingest", files={"file": ("a.mp3", b"", "audio/mpeg")})
    assert empty.status_code == 400


def test_validation_error_shape(client):
    r = client.post("/api/v1/ask", json={"question": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_ingest_pipeline_and_crud(client, ready_id):
    d = client.get(f"/api/v1/transcripts/{ready_id}").json()
    assert d["status"] == "ready" and d["language"] == "English" and d["chunk_count"] > 1
    assert d["segments"][0]["start"] == 0 and d["segments"][1]["start"] >= d["segments"][0]["start"]
    assert any(t["id"] == ready_id for t in client.get("/api/v1/transcripts").json())
    assert client.get(f"/api/v1/transcripts/{ready_id}/audio").status_code == 200
    assert client.delete(f"/api/v1/transcripts/{ready_id}").status_code == 204
    assert client.get(f"/api/v1/transcripts/{ready_id}").status_code == 404


def test_ask_grounded_and_fallback(client, ready_id, monkeypatch):
    monkeypatch.setattr(llm, "generate_text", lambda p, system=None, temperature=0.1: "Chlorophyll absorbs sunlight [1].")
    ok = client.post("/api/v1/ask", json={"question": "How does photosynthesis use chlorophyll?", "transcript_ids": [ready_id], "threshold": 0.05}).json()
    assert ok["grounded"] and ok["citations"][0]["transcript_id"] == ready_id and ok["citations"][0]["end"] >= ok["citations"][0]["start"]

    def boom(*a, **k):
        raise AssertionError("must not be called")

    monkeypatch.setattr(llm, "generate_text", boom)
    weak = client.post("/api/v1/ask", json={"question": "mortgage loan bank interest", "threshold": 0.3}).json()
    assert weak["answer"] == rag.FALLBACK and weak["citations"] == []


def test_search_with_source_filter(client, ready_id):
    r = client.post("/api/v1/search", json={"query": "tomato curry onions", "transcript_ids": [ready_id], "top_k": 3}).json()
    assert r["results"] and r["results"][0]["transcript_id"] == ready_id


def test_summary_is_cached(client, ready_id, monkeypatch):
    calls = []

    def fake(prompt, schema, system=None, temperature=0.2):
        calls.append(1)
        return SummaryResult(short_summary="s", detailed_summary="d", key_takeaways=["k"], topics=[Topic(name="n", description="d")])

    monkeypatch.setattr(llm, "generate_json", fake)
    a = client.post("/api/v1/summarize", json={"transcript_id": ready_id})
    b = client.post("/api/v1/summarize", json={"transcript_id": ready_id})
    assert a.status_code == 200 and b.json()["short_summary"] == "s" and len(calls) == 1
    client.post("/api/v1/summarize", json={"transcript_id": ready_id, "refresh": True})
    assert len(calls) == 2


def test_quiz_and_report(client, ready_id, monkeypatch):
    def fake(prompt, schema, system=None, temperature=0.2):
        if schema is QuizResult:
            return QuizResult(questions=[QuizQuestion(question="q", options=["a", "b", "c", "d"], correct_index=2, explanation="e", timestamp="00:05"),
                                         QuizQuestion(question="bad", options=["a", "b"], correct_index=9, explanation="x")])
        return ReportResult(title="t", overview="o", main_points=[TimedItem(text="p", timestamp="00:10")], decisions=[],
                            action_items=[ActionItem(task="do it", owner="Asha")], important_timestamps=[TimedItem(text="x", timestamp="00:20")])

    monkeypatch.setattr(llm, "generate_json", fake)
    q = client.post("/api/v1/quiz", json={"transcript_id": ready_id, "num_questions": 3}).json()
    assert len(q["questions"]) == 1 and q["questions"][0]["correct_index"] == 2  # invalid question dropped
    r = client.post("/api/v1/report", json={"transcript_id": ready_id, "report_type": "meeting"}).json()
    assert r["action_items"][0]["owner"] == "Asha" and r["report_type"] == "meeting"


def test_features_require_ready_transcript(client):
    assert client.post("/api/v1/summarize", json={"transcript_id": "missing"}).status_code == 404


def test_evaluation_pending_when_not_run(client):
    r = client.get("/api/v1/evaluation").json()
    assert r["status"] == "pending" and r["baseline"] is None and r["comparison"] is None
