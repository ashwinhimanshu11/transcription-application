from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field
import uuid


def new_id() -> str:
    return uuid.uuid4().hex[:8]


class Word(BaseModel):
    start: float
    end: float
    text: str
    prob: float = 1.0


class Segment(BaseModel):
    id: str = Field(default_factory=new_id)
    start: float
    end: float
    text: str
    confidence: Optional[float] = None   # 0..1 (exp of avg logprob) when known
    flags: list[str] = []                # "uncertain", "unclear", "manual"
    words: list[Word] = []


class Project(BaseModel):
    """Everything about one clip. Stored as JSON; the UI edits `segments`."""
    id: str = Field(default_factory=new_id)
    audio_path: str
    name: str
    duration: float = 0.0
    language: str = "auto"               # requested
    detected_language: Optional[str] = None
    clip_type: str = "auto"              # requested: auto|word_list|passage
    detected_type: Optional[str] = None
    type_reason: str = ""
    model: str = "large-v3"
    glossary: list[str] = []
    manual_transcript_path: Optional[str] = None
    manual_report: Optional[dict] = None
    segments: list[Segment] = []
    status: str = "new"                  # new|queued|running|done|error
    error: Optional[str] = None
    updated: float = 0.0
