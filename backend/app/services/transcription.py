"""Audio -> structured transcript using the Gemini API (Files API for large audio)."""
from __future__ import annotations

import logging
import time
from pathlib import Path

from app.config import get_settings
from app.errors import LLMError
from app.schemas import TranscriptionResult
from app.services import llm
from app.services.chunking import Segment
from app.services.timeutil import parse_ts

log = logging.getLogger(__name__)

PROMPT = """Transcribe this audio completely and accurately.
Rules:
- Keep the original language and script (Hindi in Devanagari, Tamil in Tamil script, Kannada in Kannada script, etc.). Do NOT translate.
  Pay special attention to exact spelling, vowel signs, diacritics, and word boundaries in non-English scripts; never substitute phonetically similar wrong letters.
  For code-switched speech keep each word in the language it was spoken.
- Split into sentence-level segments. Give start and end time of each segment as MM:SS (or HH:MM:SS for audio over one hour).
- Timestamps must be non-decreasing and match the audio.
- Add a speaker label (e.g. "Speaker 1") only when speakers are clearly distinguishable, otherwise null.
- Report the dominant spoken language (English name) and its ISO 639-1 code.
- Do not add commentary, summaries or sound descriptions."""


def normalize_segments(result: TranscriptionResult) -> list[dict]:
    """Convert raw Gemini output into clean, monotonic float-second segments."""
    out: list[dict] = []
    prev_end = 0.0
    for seg in result.segments:
        text = seg.text.strip()
        if not text:
            continue
        start = max(parse_ts(seg.start), 0.0)
        start = max(start, prev_end - 0.5)  # tolerate tiny overlaps, never go backwards much
        end = max(parse_ts(seg.end), start)
        out.append({"start": round(start, 2), "end": round(end, 2), "text": text, "speaker": seg.speaker})
        prev_end = end
    return out


def transcribe_audio(path: Path, mime_type: str, language_hint: str | None = None) -> tuple[TranscriptionResult, list[dict]]:
    from google.genai import types

    s = get_settings()
    client = llm.get_client()
    prompt = PROMPT
    if language_hint and language_hint.lower() != "auto":
        prompt += (
            f"\n- Spoken language hint: {language_hint}. Transcribe in {language_hint} using its proper native script "
            "and accurate spelling (keep spoken English words in English if code-switched)."
        )

    uploaded = None
    try:
        uploaded = llm._with_retries(lambda: client.files.upload(file=str(path), config=types.UploadFileConfig(mime_type=mime_type)))
        deadline = time.time() + s.gemini_timeout_s
        while getattr(getattr(uploaded, "state", None), "name", "ACTIVE") == "PROCESSING":
            if time.time() > deadline:
                raise LLMError("Timed out while Gemini was processing the uploaded audio.")
            time.sleep(3)
            uploaded = client.files.get(name=uploaded.name)
        if getattr(getattr(uploaded, "state", None), "name", "") == "FAILED":
            raise LLMError("Gemini could not process this audio file.")

        used_model = s.transcription_model

        def call(model: str) -> TranscriptionResult:
            nonlocal used_model
            used_model = model
            kwargs = {
                "temperature": 0.0,
                "response_mime_type": "application/json",
                "response_schema": TranscriptionResult,
                "max_output_tokens": 65536,
            }
            if llm._supports_thinking_zero(model):
                kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
            cfg = types.GenerateContentConfig(**kwargs)
            resp = client.models.generate_content(model=model, contents=[uploaded, prompt], config=cfg)
            return TranscriptionResult.model_validate_json(resp.text or "")

        result = llm._with_failover(
            call,
            primary=s.transcription_model,
            attempts=len(llm.TRANSCRIPTION_FALLBACKS),
            fallbacks=llm.TRANSCRIPTION_FALLBACKS,
        )
        log.info("Transcribed %s using %s (%s)", path.name, used_model, result.language)
    finally:
        if uploaded is not None:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:  # noqa: BLE001
                log.debug("Could not delete remote audio file", exc_info=True)

    segments = normalize_segments(result)
    if not segments:
        raise LLMError("Transcription returned no speech. The audio may be silent or unsupported.")
    return result, segments


def to_chunk_segments(segments: list[dict]) -> list[Segment]:
    return [Segment(s["start"], s["end"], s["text"]) for s in segments]
