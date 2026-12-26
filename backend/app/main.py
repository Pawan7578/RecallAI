"""RecallAI FastAPI application."""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import router
from app.config import get_settings
from app.database import engine, init_db
from app.errors import AppError

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("recallai")


def _warmup_embeddings() -> None:
    try:
        from app.services.vectorstore import get_store

        store = get_store()
        emb = store.embeddings
        if hasattr(emb, "warmup"):
            emb.warmup()
            if store.count() > 0:
                store.search("warmup", k=1, threshold=1.0)
            log.info("Embedding model warmed up and ready")
    except Exception:  # noqa: BLE001
        log.warning("Background embedding warmup failed", exc_info=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.services.ingest import recover_stale_transcripts

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    recover_stale_transcripts()
    threading.Thread(target=_warmup_embeddings, daemon=True).start()
    log.info("RecallAI started (model=%s, embeddings=%s)", settings.gemini_model, settings.embedding_model)
    yield


app = FastAPI(title="RecallAI API", version="1.0.0", description="Multilingual audio intelligence: transcribe, search, ask, summarize.", lifespan=lifespan)
_allow_all = "*" in settings.cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all else list(settings.cors_origins),
    allow_origin_regex=None if _allow_all else (settings.cors_origin_regex or None),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Range", "Accept-Ranges"],
)
app.include_router(router)


def _err(status: int, code: str, message: str, extra=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if extra is not None:
        body["error"]["details"] = extra
    return JSONResponse(status_code=status, content=body)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return _err(exc.status_code, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return _err(422, "validation_error", "Request validation failed", details)


@app.exception_handler(Exception)
async def unhandled_handler(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return _err(500, "internal_error", "Internal server error")


@app.get("/health", tags=["system"])
def health():
    status = {"status": "ok", "database": "ok", "gemini_configured": bool(settings.gemini_api_key)}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        status.update(status="degraded", database="unavailable")
        return JSONResponse(status_code=503, content=status)
    return status
