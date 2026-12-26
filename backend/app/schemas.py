"""Pydantic request/response models, including the JSON schemas Gemini must follow."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- Transcription (Gemini structured output) ----------
class RawSegment(BaseModel):
    start: str = Field(description="Segment start as MM:SS or HH:MM:SS")
    end: str = Field(description="Segment end as MM:SS or HH:MM:SS")
    speaker: Optional[str] = Field(default=None, description="Speaker label if distinguishable")
    text: str = Field(description="Verbatim sentence-level transcript text in the original language/script")


class TranscriptionResult(BaseModel):
    language: str = Field(description="Dominant spoken language, English name, e.g. 'Hindi'")
    language_code: str = Field(description="ISO 639-1 code of the dominant language, e.g. 'hi'")
    segments: list[RawSegment]


class SegmentOut(BaseModel):
    start: float
    end: float
    text: str
    speaker: Optional[str] = None


# ---------- Transcript API ----------
class IngestResponse(BaseModel):
    id: str
    status: str
    filename: str


class TranscriptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    filename: str
    status: str
    error: Optional[str] = None
    language: Optional[str] = None
    language_code: Optional[str] = None
    duration_seconds: Optional[float] = None
    size_bytes: int = 0
    chunk_count: int = 0
    created_at: datetime


class TranscriptDetail(TranscriptSummary):
    transcription_model: Optional[str] = None
    embedding_model: Optional[str] = None
    segments: list[SegmentOut] = Field(default_factory=list)
    full_text: Optional[str] = None

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        # Coerce None segments (mid-processing) to empty list before validation
        if hasattr(obj, "segments") and obj.segments is None:
            obj.segments = []
        return super().model_validate(obj, *args, **kwargs)


# ---------- Ask / search ----------
class Citation(BaseModel):
    index: int
    transcript_id: str
    filename: str
    start: float
    end: float
    text: str
    score: float
    language: Optional[str] = None


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    transcript_ids: Optional[list[str]] = None
    top_k: int = Field(default=5, ge=1, le=20)
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class AskResponse(BaseModel):
    answer: str
    grounded: bool
    citations: list[Citation]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    transcript_ids: Optional[list[str]] = None
    top_k: int = Field(default=8, ge=1, le=30)
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class SearchResponse(BaseModel):
    results: list[Citation]


# ---------- Summary ----------
class Topic(BaseModel):
    name: str
    description: str


class SummaryResult(BaseModel):
    short_summary: str = Field(description="2-3 sentence summary")
    detailed_summary: str = Field(description="Multi-paragraph detailed summary")
    key_takeaways: list[str]
    topics: list[Topic]


class SummaryResponse(SummaryResult):
    transcript_id: str
    filename: str


class SummarizeRequest(BaseModel):
    transcript_id: str
    output_language: str = "English"
    refresh: bool = False


# ---------- Quiz ----------
class QuizQuestion(BaseModel):
    question: str
    options: list[str] = Field(description="Exactly 4 answer options")
    correct_index: int = Field(description="0-based index of the correct option")
    explanation: str
    timestamp: Optional[str] = Field(default=None, description="MM:SS where the answer is discussed")


class QuizResult(BaseModel):
    questions: list[QuizQuestion]


class QuizResponse(QuizResult):
    transcript_id: str
    filename: str


class QuizRequest(BaseModel):
    transcript_id: str
    num_questions: int = Field(default=5, ge=3, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    output_language: str = "English"
    refresh: bool = False


# ---------- Report ----------
class TimedItem(BaseModel):
    text: str
    timestamp: Optional[str] = Field(default=None, description="MM:SS")


class ActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    due: Optional[str] = None
    timestamp: Optional[str] = None


class ReportResult(BaseModel):
    title: str
    overview: str
    main_points: list[TimedItem]
    decisions: list[TimedItem]
    action_items: list[ActionItem]
    important_timestamps: list[TimedItem]


class ReportResponse(ReportResult):
    transcript_id: str
    filename: str
    report_type: str


class ReportRequest(BaseModel):
    transcript_id: str
    report_type: Literal["meeting", "lecture"] = "meeting"
    output_language: str = "English"
    refresh: bool = False
