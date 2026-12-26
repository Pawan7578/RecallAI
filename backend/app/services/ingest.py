"""Background pipelines: YouTube download -> transcribe -> chunk -> embed -> store + crash recovery."""
from __future__ import annotations

import base64
import logging
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path

from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import Transcript
from app.services.chunking import chunk_segments
from app.services.transcription import to_chunk_segments, transcribe_audio
from app.services.vectorstore import build_chunk_records, get_store

log = logging.getLogger(__name__)
# Serialize yt-dlp + JS challenge solver runs so concurrent imports stay within 512MB hosts.
_YT_DOWNLOAD_LOCK = threading.Lock()

ALLOWED_AUDIO = {
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".ogg": "audio/ogg", ".flac": "audio/flac", ".aiff": "audio/aiff", ".aif": "audio/aiff",
}

YT_URL_RE = re.compile(
    r"^(https?://)?(www\.)?"
    r"(youtube\.com/(watch\?.*v=|shorts/|live/)|youtu\.be/)"
    r"([A-Za-z0-9_\-]{11})"
)


def _set(db, t: Transcript, **fields) -> None:
    for k, v in fields.items():
        setattr(t, k, v)
    db.commit()


def _cleanup_prefix(upload_dir: Path, stem: str) -> None:
    for p in upload_dir.glob(f"{stem}.*"):
        p.unlink(missing_ok=True)


def run_pipeline(transcript_id: str) -> None:
    s = get_settings()
    db = SessionLocal()
    try:
        t = db.get(Transcript, transcript_id)
        if t is None:
            return
        _set(db, t, status="transcribing", error=None)
        hint = (t.outputs or {}).get("language_hint")
        result, segments = (
            transcribe_audio(Path(t.stored_path), t.mime_type, language_hint=hint)
            if hint
            else transcribe_audio(Path(t.stored_path), t.mime_type)
        )
        full_text = "\n".join(seg["text"] for seg in segments)
        _set(
            db, t,
            status="chunking", segments=segments, full_text=full_text,
            language=result.language, language_code=result.language_code,
            duration_seconds=segments[-1]["end"], transcription_model=s.transcription_model,
        )
        chunks = chunk_segments(to_chunk_segments(segments), s.chunk_target_tokens, s.chunk_max_tokens, s.chunk_overlap_ratio)
        _set(db, t, status="embedding", chunk_count=len(chunks))
        store = get_store()
        store.delete_transcript(t.id)  # re-runs start clean
        store.add_chunks(build_chunk_records(t.id, t.filename, t.language, chunks))
        _set(db, t, status="ready", embedding_model=store.model_name)
        log.info("Transcript %s ready (%d chunks)", t.id, len(chunks))
    except Exception as exc:  # noqa: BLE001 - surface any failure on the record
        log.exception("Pipeline failed for %s", transcript_id)
        db.rollback()
        t = db.get(Transcript, transcript_id)
        if t is not None:
            _set(db, t, status="failed", error=str(getattr(exc, "message", exc))[:1000])
    finally:
        db.close()


def _write_cookies(upload_dir: Path, stem: str, raw: str) -> tuple[Path | None, bool]:
    """Return (writable_cookie_file, should_unlink). Copies Secret Files to /tmp so yt-dlp can update them."""
    secret = Path("/etc/secrets/yt_cookies.txt")
    if secret.is_file():
        text = secret.read_text(encoding="utf-8")
    elif raw:
        text = raw.replace("\\n", "\n").replace("\r\n", "\n")
        if "\t" not in text and not text.lstrip().startswith("#"):
            try:
                text = base64.b64decode(text).decode("utf-8")
            except Exception:  # noqa: BLE001
                pass
    else:
        return None, False
    p = upload_dir / f"{stem}.cookies.txt"
    p.write_text(text.rstrip("\n") + "\n", encoding="utf-8")
    return p, True


def run_youtube_pipeline(transcript_id: str, url: str) -> None:
    """Download YouTube audio via yt-dlp, update record with title/file, then run transcription pipeline."""
    s = get_settings()
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    stem = uuid.uuid4().hex
    out_tmpl = str(s.upload_dir / f"{stem}.%(ext)s")
    db = SessionLocal()
    cookie_path: Path | None = None
    unlink_cookie = False
    try:
        t = db.get(Transcript, transcript_id)
        if t is None:
            return
        _set(db, t, status="downloading", error=None)
        base_cmd = [
            "yt-dlp",
            "--no-playlist",
            *(["--no-js-runtimes", "--js-runtimes", "quickjs"] if shutil.which("qjs") else []),
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "-x",  # extract audio (skips re-encoding when already m4a)
            "--audio-format", "m4a",
            "--max-filesize", f"{s.max_upload_mb}m",
        ]
        cookie_path, unlink_cookie = _write_cookies(s.upload_dir, stem, s.yt_cookies)
        if cookie_path is not None:
            cmd = [*base_cmd, "--cookies", str(cookie_path), "-o", out_tmpl, "--print", "title", "--print", "after_move:filepath", url]
        else:
            cmd = [
                *base_cmd,
                "--extractor-args", "youtube:player_client=android,web,default",
                "--add-header", "User-Agent:com.google.android.youtube/19.09.37 (Linux; U; Android 11) gzip",
                "-o", out_tmpl, "--print", "title", "--print", "after_move:filepath", url,
            ]
        with _YT_DOWNLOAD_LOCK:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode != 0 and cookie_path is not None:
                err_txt = result.stderr or result.stdout
                if "No player URL available" in err_txt or "Requested format is not available" in err_txt:
                    log.warning("Retrying YouTube download with tv_samsung,web_safari,web clients for %s", transcript_id)
                    fallback_cmd = [
                        *base_cmd, "--cookies", str(cookie_path),
                        "--extractor-args", "youtube:player_client=tv_samsung,web_safari,web",
                        "-o", out_tmpl, "--print", "title", "--print", "after_move:filepath", url,
                    ]
                    result = subprocess.run(fallback_cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            err = (result.stderr or result.stdout).strip().splitlines()
            last = next((line for line in reversed(err) if line.strip()), "unknown error")
            raise RuntimeError(f"yt-dlp failed: {last}")

        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if len(lines) < 2:
            raise RuntimeError("yt-dlp did not return title and file path.")
        raw_title, filepath = lines[-2], lines[-1]
        dest = Path(filepath)
        if not dest.is_file():
            raise RuntimeError("yt-dlp reported success but the audio file was not found.")

        ext = dest.suffix.lower()
        safe_title = re.sub(r'[\\/:*?"<>|\r\n]+', " ", raw_title).strip()[:200]
        filename = f"{safe_title}{ext}" if safe_title else dest.name
        _set(
            db, t,
            filename=filename,
            stored_path=str(dest),
            mime_type=ALLOWED_AUDIO.get(ext, "audio/mp4"),
            size_bytes=dest.stat().st_size,
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("YouTube download failed for %s", transcript_id)
        _cleanup_prefix(s.upload_dir, stem)
        db.rollback()
        t = db.get(Transcript, transcript_id)
        if t is not None:
            msg = "Download timed out (>5 min). Try a shorter video." if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
            _set(db, t, status="failed", error=msg[:1000])
        return
    finally:
        if unlink_cookie and cookie_path is not None:
            cookie_path.unlink(missing_ok=True)
        db.close()

    run_pipeline(transcript_id)


def recover_stale_transcripts() -> None:
    """Resume transcripts interrupted mid-pipeline by a server restart, or mark unrecoverable ones failed."""
    db = SessionLocal()
    try:
        stale = list(db.scalars(select(Transcript).where(Transcript.status.notin_(["ready", "failed"]))))
        for t in stale:
            has_file = bool(t.stored_path) and Path(t.stored_path).is_file()
            source_url = (t.outputs or {}).get("source_url")
            if has_file:
                _set(db, t, status="uploaded", error=None)
                log.info("Resuming interrupted transcript %s (%s)", t.id, t.filename)
                threading.Thread(target=run_pipeline, args=(t.id,), daemon=True).start()
            elif source_url:
                # Never auto-restart YouTube downloads at boot so a memory spike cannot trigger a crash loop.
                _set(db, t, status="failed", error="Download interrupted by server restart. Click Retry to download again.")
            else:
                _set(db, t, status="failed", error="Interrupted by server restart and audio file is missing.")
    finally:
        db.close()
