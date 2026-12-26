"""Thin Gemini wrapper: fast failover, separate fast/upload timeouts, streaming, structured JSON."""
from __future__ import annotations

import logging
import time
from functools import lru_cache
from typing import Iterator, Type, TypeVar

from pydantic import BaseModel

from app.config import get_settings
from app.errors import ConfigError, LLMError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Fast fallback chain for interactive text/JSON calls.
_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
)

# Accuracy-first fallback chain for non-English / multilingual audio transcription.
TRANSCRIPTION_FALLBACKS = (
    "gemini-3-flash-preview",
    "gemini-flash-latest",
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
)


@lru_cache
def get_client():
    """Client with full configured timeout (used for audio upload + long transcription)."""
    s = get_settings()
    if not s.gemini_api_key:
        raise ConfigError("GEMINI_API_KEY is not set. Add it to your .env file (see README).")
    from google import genai
    from google.genai import types

    return genai.Client(api_key=s.gemini_api_key, http_options=types.HttpOptions(timeout=s.gemini_timeout_s * 1000))


@lru_cache
def get_fast_client():
    """Client with a tight timeout for interactive text/JSON calls so stalls fail over quickly."""
    s = get_settings()
    if not s.gemini_api_key:
        raise ConfigError("GEMINI_API_KEY is not set. Add it to your .env file (see README).")
    from google import genai
    from google.genai import types

    fast_ms = min(s.gemini_timeout_s, 45) * 1000
    return genai.Client(api_key=s.gemini_api_key, http_options=types.HttpOptions(timeout=fast_ms))


def _candidate_models(primary: str, fallbacks: tuple[str, ...] = _FALLBACK_MODELS) -> list[str]:
    seen = [primary]
    for m in fallbacks:
        if m not in seen:
            seen.append(m)
    return seen


def _supports_thinking_zero(model: str) -> bool:
    # flash-lite models (e.g. 3.5-flash-lite, flash-lite-latest) are non-thinking and reject thinking_budget=0;
    # thinking-enabled models benefit massively from disabling extended thinking.
    return model in {
        "gemini-3-flash-preview",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash",
    }


def _with_failover(
    fn_for_model,
    primary: str | None = None,
    attempts: int = 3,
    fallbacks: tuple[str, ...] = _FALLBACK_MODELS,
):
    """Run fn_for_model(model), rotating to fallback models on 503/429/404/timeout."""
    primary = primary or get_settings().gemini_model
    models = _candidate_models(primary, fallbacks)
    last: Exception | None = None
    for i in range(attempts):
        model = models[min(i, len(models) - 1)]
        try:
            return fn_for_model(model)
        except ConfigError:
            raise
        except Exception as exc:  # noqa: BLE001 - SDK raises many error types
            last = exc
            log.warning("Gemini call failed on %s (%s/%s): %s", model, i + 1, attempts, exc)
            if i < attempts - 1:
                time.sleep(0.5)
    raise LLMError(f"Gemini request failed after {attempts} attempts: {last}")


def _with_retries(fn, attempts: int = 3):
    """Backwards-compatible retry helper for non-model calls (e.g. files.upload)."""
    last: Exception | None = None
    for i in range(attempts):
        try:
            return fn()
        except ConfigError:
            raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            log.warning("Gemini request failed (%s/%s): %s", i + 1, attempts, exc)
            if i < attempts - 1:
                time.sleep(1.5 * (i + 1))
    raise LLMError(f"Gemini request failed after {attempts} attempts: {last}")


def _text_config(model: str, system: str | None, temperature: float):
    from google.genai import types

    kwargs = {"system_instruction": system, "temperature": temperature}
    if _supports_thinking_zero(model):
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    return types.GenerateContentConfig(**kwargs)


def generate_text(prompt: str, system: str | None = None, temperature: float = 0.1) -> str:
    client = get_fast_client()

    def call(model: str) -> str:
        cfg = _text_config(model, system, temperature)
        resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
        return (resp.text or "").strip()

    return _with_failover(call)


def generate_text_stream(prompt: str, system: str | None = None, temperature: float = 0.1) -> Iterator[str]:
    """Stream text deltas from Gemini with failover before the first chunk arrives."""
    client = get_fast_client()
    models = _candidate_models(get_settings().gemini_model)
    last: Exception | None = None
    for i, model in enumerate(models[:3]):
        yielded = False
        try:
            cfg = _text_config(model, system, temperature)
            stream = client.models.generate_content_stream(model=model, contents=prompt, config=cfg)
            for chunk in stream:
                if chunk.text:
                    yielded = True
                    yield chunk.text
            return
        except ConfigError:
            raise
        except Exception as exc:  # noqa: BLE001
            last = exc
            log.warning("Gemini stream failed on %s (%s/3): %s", model, i + 1, exc)
            if yielded:
                raise LLMError(f"Gemini stream interrupted: {exc}") from exc
            time.sleep(0.5)
    raise LLMError(f"Gemini stream failed after failover: {last}")


def generate_json(prompt: str, schema: Type[T], system: str | None = None, temperature: float = 0.2) -> T:
    from google.genai import types

    client = get_fast_client()

    def call(model: str) -> T:
        kwargs = {
            "system_instruction": system,
            "temperature": temperature,
            "response_mime_type": "application/json",
            "response_schema": schema,
        }
        if _supports_thinking_zero(model):
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        cfg = types.GenerateContentConfig(**kwargs)
        resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
        return schema.model_validate_json(resp.text or "")

    return _with_failover(call)
