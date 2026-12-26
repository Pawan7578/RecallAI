"""REST API v1."""
from __future__ import annotations

import json
import logging
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import AppError, ConfigError, NotFoundError
from app.models import Transcript
from app.schemas import (
    AskRequest, AskResponse, IngestResponse, QuizRequest, QuizResponse, QuizResult,
    ReportRequest, ReportResponse, SearchRequest, SearchResponse, SummarizeRequest,
    SummaryResponse, SummaryResult, ReportResult, TranscriptDetail, TranscriptSummary,
)
from app.services import eval_report, features, rag
from app.services.ingest import ALLOWED_AUDIO, YT_URL_RE, run_pipeline, run_youtube_pipeline
from app.services.vectorstore import get_store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")


class IngestUrlRequest(BaseModel):
    url: str
    language: str = "auto"


def _get(db: Session, transcript_id: str) -> Transcript:
    t = db.get(Transcript, transcript_id)
    if t is None:
        raise NotFoundError("Transcript")
    return t


def _ready(db: Session, transcript_id: str) -> Transcript:
    t = _get(db, transcript_id)
    if t.status != "ready":
        raise AppError(409, "not_ready", f"Transcript is '{t.status}'. Wait until processing finishes.")
    return t


def _save_output(db: Session, t: Transcript, key: str, data: dict) -> None:
    outputs = dict(t.outputs or {})
    outputs[key] = data
    t.outputs = outputs  # reassign so SQLAlchemy detects the JSON change
    db.commit()


# ---------------- ingestion & transcripts ----------------
@router.post("/ingest", response_model=IngestResponse, status_code=202)
async def ingest(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    language: str = Form("auto"),
    db: Session = Depends(get_db),
):
    s = get_settings()
    if not s.gemini_api_key:
        raise ConfigError("GEMINI_API_KEY is not set. Add it to your .env file (see README).")
    original = Path(file.filename or "audio").name[:255]
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_AUDIO:
        raise AppError(415, "unsupported_type", f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO))}")

    s.upload_dir.mkdir(parents=True, exist_ok=True)
    dest = s.upload_dir / f"{uuid.uuid4().hex}{ext}"  # never trust the client's filename on disk
    limit, size = s.max_upload_mb * 1024 * 1024, 0
    try:
        with open(dest, "wb") as out:
            while block := await file.read(1024 * 1024):
                size += len(block)
                if size > limit:
                    raise AppError(413, "file_too_large", f"File exceeds the {s.max_upload_mb} MB limit.")
                out.write(block)
        if size == 0:
            raise AppError(400, "empty_file", "The uploaded file is empty.")
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    outputs = {}
    hint = language.strip()
    if hint and hint.lower() != "auto":
        outputs["language_hint"] = hint[:64]

    t = Transcript(filename=original, stored_path=str(dest), mime_type=ALLOWED_AUDIO[ext], size_bytes=size, status="uploaded", outputs=outputs)
    db.add(t)
    db.commit()
    background.add_task(run_pipeline, t.id)
    return IngestResponse(id=t.id, status=t.status, filename=t.filename)


@router.post("/ingest_url", response_model=IngestResponse, status_code=202)
async def ingest_url(req: IngestUrlRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Queue a YouTube URL download + transcription in the background and return immediately."""
    s = get_settings()
    if not s.gemini_api_key:
        raise ConfigError("GEMINI_API_KEY is not set. Add it to your .env file (see README).")
    url = req.url.strip()
    m = YT_URL_RE.match(url)
    if not m:
        raise AppError(400, "invalid_url", "Only YouTube URLs are supported (youtube.com or youtu.be).")
    if shutil.which("yt-dlp") is None:
        raise AppError(500, "yt_dlp_missing", "yt-dlp is not installed in the backend container.")

    video_id = m.group(5)
    outputs = {"source_url": url}
    hint = req.language.strip()
    if hint and hint.lower() != "auto":
        outputs["language_hint"] = hint[:64]

    t = Transcript(
        filename=f"YouTube ({video_id})",
        stored_path="",
        mime_type="audio/mp4",
        size_bytes=0,
        status="downloading",
        outputs=outputs,
    )
    db.add(t)
    db.commit()
    background.add_task(run_youtube_pipeline, t.id, url)
    return IngestResponse(id=t.id, status=t.status, filename=t.filename)


@router.get("/transcripts", response_model=list[TranscriptSummary])
def list_transcripts(db: Session = Depends(get_db)):
    return db.scalars(select(Transcript).order_by(Transcript.created_at.desc())).all()


@router.get("/transcripts/{transcript_id}", response_model=TranscriptDetail)
def get_transcript(transcript_id: str, db: Session = Depends(get_db)):
    t = _get(db, transcript_id)
    # Ensure segments is never None — it may be null in DB while still processing
    if t.segments is None:
        t.segments = []
    return t


@router.get("/transcripts/{transcript_id}/audio")
def get_audio(transcript_id: str, db: Session = Depends(get_db)):
    t = _get(db, transcript_id)
    if not t.stored_path or not Path(t.stored_path).is_file():
        raise NotFoundError("Audio file")
    return FileResponse(t.stored_path, media_type=t.mime_type, filename=t.filename)


@router.post("/transcripts/{transcript_id}/retry", response_model=IngestResponse, status_code=202)
def retry(transcript_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    t = _get(db, transcript_id)
    if t.status != "failed":
        raise AppError(409, "not_failed", "Only failed transcripts can be retried.")
    has_file = bool(t.stored_path) and Path(t.stored_path).is_file()
    source_url = (t.outputs or {}).get("source_url")
    if has_file:
        t.status, t.error = "uploaded", None
        db.commit()
        background.add_task(run_pipeline, t.id)
    elif source_url:
        t.status, t.error = "downloading", None
        db.commit()
        background.add_task(run_youtube_pipeline, t.id, source_url)
    else:
        raise AppError(400, "missing_audio", "Audio file is missing and no source URL is available to retry.")
    return IngestResponse(id=t.id, status=t.status, filename=t.filename)


@router.delete("/transcripts/{transcript_id}", status_code=204)
def delete_transcript(transcript_id: str, db: Session = Depends(get_db)):
    t = _get(db, transcript_id)
    try:
        get_store().delete_transcript(t.id)
    except Exception:  # noqa: BLE001 - vectors may not exist yet (e.g. failed upload)
        log.warning("Could not delete vectors for %s", t.id, exc_info=True)
    if t.stored_path:
        p = Path(t.stored_path)
        if p.is_file():
            p.unlink(missing_ok=True)
    db.delete(t)
    db.commit()
    return Response(status_code=204)


# ---------------- RAG ----------------
@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    res = rag.answer_question(req.question, get_store(), req.transcript_ids, req.top_k, req.threshold)
    return AskResponse(answer=res["answer"], grounded=res["grounded"], citations=res["citations"])


@router.post("/ask/stream")
def ask_stream(req: AskRequest):
    def gen():
        try:
            for ev in rag.answer_question_stream(req.question, get_store(), req.transcript_ids, req.top_k, req.threshold):
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        except AppError as exc:
            yield json.dumps({"type": "error", "message": exc.message}) + "\n"
        except Exception:  # noqa: BLE001
            log.exception("Streaming /ask failed")
            yield json.dumps({"type": "error", "message": "Internal server error"}) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@router.post("/search", response_model=SearchResponse)
def search(req: SearchRequest):
    s = get_settings()
    thr = s.relevance_threshold if req.threshold is None else req.threshold
    hits = get_store().search(req.query, k=req.top_k, threshold=thr, transcript_ids=req.transcript_ids)
    return SearchResponse(results=[rag.to_citation(i, h) for i, h in enumerate(hits, 1)])


# ---------------- AI features ----------------
@router.post("/summarize", response_model=SummaryResponse)
def summarize(req: SummarizeRequest, db: Session = Depends(get_db)):
    t = _ready(db, req.transcript_id)
    key = f"summary:{req.output_language}"
    cached = (t.outputs or {}).get(key)
    if cached and not req.refresh:
        out = SummaryResult(**cached)
    else:
        out = features.summarize(t, req.output_language)
        _save_output(db, t, key, out.model_dump())
    return SummaryResponse(transcript_id=t.id, filename=t.filename, **out.model_dump())


@router.post("/quiz", response_model=QuizResponse)
def quiz(req: QuizRequest, db: Session = Depends(get_db)):
    t = _ready(db, req.transcript_id)
    key = f"quiz:{req.num_questions}:{req.difficulty}:{req.output_language}"
    cached = (t.outputs or {}).get(key)
    if cached and not req.refresh:
        out = QuizResult(**cached)
    else:
        out = features.make_quiz(t, req.num_questions, req.difficulty, req.output_language)
        _save_output(db, t, key, out.model_dump())
    return QuizResponse(transcript_id=t.id, filename=t.filename, **out.model_dump())


@router.post("/report", response_model=ReportResponse)
def report(req: ReportRequest, db: Session = Depends(get_db)):
    t = _ready(db, req.transcript_id)
    key = f"report:{req.report_type}:{req.output_language}"
    cached = (t.outputs or {}).get(key)
    if cached and not req.refresh:
        out = ReportResult(**cached)
    else:
        out = features.make_report(t, req.report_type, req.output_language)
        _save_output(db, t, key, out.model_dump())
    return ReportResponse(transcript_id=t.id, filename=t.filename, report_type=req.report_type, **out.model_dump())


# ---------------- evaluation & settings ----------------
@router.get("/evaluation")
def evaluation():
    return eval_report.load_evaluation()


@router.get("/settings")
def public_settings():
    s = get_settings()
    return {
        "gemini_model": s.gemini_model, "transcription_model": s.transcription_model,
        "gemini_configured": bool(s.gemini_api_key),
        "embedding_model": s.embedding_model, "max_upload_mb": s.max_upload_mb,
        "chunk_target_tokens": s.chunk_target_tokens, "chunk_max_tokens": s.chunk_max_tokens,
        "chunk_overlap_ratio": s.chunk_overlap_ratio, "retrieval_top_k": s.retrieval_top_k,
        "relevance_threshold": s.relevance_threshold, "allowed_extensions": sorted(ALLOWED_AUDIO),
    }
