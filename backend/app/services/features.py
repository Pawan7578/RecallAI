"""Summary, quiz and report generation (Gemini structured output)."""
from __future__ import annotations

from app.errors import LLMError
from app.models import Transcript
from app.schemas import QuizResult, ReportResult, SummaryResult
from app.services import llm
from app.services.timeutil import fmt_ts

MAX_CHARS = 400_000  # ~100k tokens; far below Gemini's context window
SYS = "You analyse audio transcripts. Use only information present in the transcript; never invent facts. Timestamps are MM:SS (or H:MM:SS) and must come from the transcript markers."


def transcript_text(t: Transcript) -> str:
    lines = [f"[{fmt_ts(s['start'])}] " + (f"{s['speaker']}: " if s.get("speaker") else "") + s["text"] for s in (t.segments or [])]
    text = "\n".join(lines)
    return text[:MAX_CHARS] + ("\n[...transcript truncated...]" if len(text) > MAX_CHARS else "")


def summarize(t: Transcript, language: str = "English") -> SummaryResult:
    prompt = f"Write a smart summary of this recording in {language}.\nProvide: short_summary (2-3 sentences), detailed_summary (several paragraphs), key_takeaways (5-8 bullets), topics (important topics with one-line descriptions).\n\nTRANSCRIPT:\n{transcript_text(t)}"
    return llm.generate_json(prompt, SummaryResult, system=SYS)


def make_quiz(t: Transcript, n: int, difficulty: str, language: str = "English") -> QuizResult:
    prompt = (
        f"Create {n} {difficulty}-difficulty multiple-choice questions in {language} that test understanding of this recording.\n"
        "Each has exactly 4 plausible options, one correct (correct_index 0-3), a short explanation, and the MM:SS timestamp where it is discussed. "
        f"Cover different parts of the recording; avoid trick questions.\n\nTRANSCRIPT:\n{transcript_text(t)}"
    )
    res = llm.generate_json(prompt, QuizResult, system=SYS, temperature=0.5)
    valid = [q for q in res.questions if len(q.options) >= 2 and 0 <= q.correct_index < len(q.options)]
    if not valid:
        raise LLMError("The model returned no valid quiz questions. Please try again.")
    return QuizResult(questions=valid[:n])


def make_report(t: Transcript, report_type: str, language: str = "English") -> ReportResult:
    focus = "decisions made, action items (task, owner, due date if stated)" if report_type == "meeting" else "key concepts taught, definitions, examples, and follow-up study actions (as action_items); decisions may be empty"
    prompt = (
        f"Produce a structured {report_type} report in {language}: title, overview, main_points, decisions, action_items, important_timestamps.\n"
        f"Focus on: main discussion points, {focus}. Every item should carry an MM:SS timestamp from the transcript. "
        f"Use empty lists when the transcript contains nothing for a section.\n\nTRANSCRIPT:\n{transcript_text(t)}"
    )
    return llm.generate_json(prompt, ReportResult, system=SYS)
