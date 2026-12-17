"""What the API takes and returns.

The subject is required on every ask, because it is the retrieval filter and there is no
sensible default -- guessing it would mean answering a chemistry question out of biology
papers. The grade goes out with every answer, so the screen can show the student how
well the papers actually covered what they asked.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from ..models import Coverage, Subject

class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    subject: Subject
    chat_id: int | None = None          # continue a chat; omitted starts a new one

class SourceCard(BaseModel):
    """What a source card shows. Never search_text, never the embedding, never a chunk
    from another subject."""
    chunk_id: str
    citation: str
    subject: str
    text: str
    marks: int | None = None
    command_word: str | None = None
    paper_id: str | None = None
    part_id: str | None = None
    pages: str | None = None
    figure: str | None = None
    figure_is_image: bool = False
    has_mark_scheme: bool = False
    kind: str = "qp"
    similarity: float | None = None

# The subject the similarity bands were measured against. One value, because the
# screen has to say it twice -- on a fresh answer and again on a saved one -- and
# two copies of it drift apart the first time somebody re-measures.
THRESHOLDS_MEASURED_ON = "biology"

class AnswerOut(BaseModel):
    chat_id: int
    message_id: int
    text: str
    coverage: Coverage
    coverage_label: str
    top_similarity: float
    citations: list[str] = []
    chunk_ids: list[str] = []
    used_correction: bool = False
    computed: list[str] = []
    thresholds_measured_on: str = THRESHOLDS_MEASURED_ON

class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    coverage: Coverage | None = None
    top_similarity: float | None = None
    chunk_ids: list[str] = []
    rating: str | None = None
    created_at: datetime

class ChatOut(BaseModel):
    id: int
    subject: str
    title: str
    updated_at: datetime
    messages: list[MessageOut] = []

class ChatSummaryOut(BaseModel):
    id: int
    subject: str
    title: str
    updated_at: datetime
    messages: int

class FeedbackIn(BaseModel):
    message_id: int
    rating: str | None = None           # "up" or "down"
    correction: str | None = Field(default=None, max_length=8000)

class FeedbackOut(BaseModel):
    ok: bool
    correction_id: int | None = None
    status: str | None = None
    chunk_id: str | None = None
    message: str = ""

class CorrectionOut(BaseModel):
    id: int
    subject: str
    question: str
    text: str
    status: str
    chunk_id: str | None = None
    created_at: datetime

class StatusOut(BaseModel):
    chunks: int
    collection: str
    embed_model: str
    ollama_model: str
    ollama_ready: bool
    ollama_error: str | None = None
    subjects: list[str]
    auto_approve: bool
    sim_strong: float
    sim_weak: float
    top_k: int
    # Which subject the bands above were measured on, so a conversation opened from
    # history can carry the same caveat a fresh answer does.
    thresholds_measured_on: str = THRESHOLDS_MEASURED_ON
