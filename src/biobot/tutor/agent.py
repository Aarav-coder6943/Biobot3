"""The tutor. Retrieve, grade, build the prompt, stream the answer.

Generation is illegal until the set has a grade, so there is one path through this file
and the grade is on it. If the grade is "not covered", the stream's job is the refusal:
no sources go into the prompt and the coverage rules tell the model to say so and stop.

Follow-ups. "why?" or "and in plants?" cannot be embedded on their own -- there is
nothing in them to match -- so a short follow-up is prefixed with the previous question
*for retrieval only*. The test is deliberately conservative: "Define pathogen. [1]" is a
standalone question that happens to be short, and polluting its query with the last one
would retrieve the wrong paper.

The chat has no state here. History comes in from the database with the request and goes
back to it afterwards; the server remembers nothing between calls.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from ..config import Settings, get_settings
from ..models import Coverage, Subject
from ..retrieve.retriever import Retrieval, Retriever
from . import calc
from .context import Budget, Turn, approx_tokens, fit
from .prompts import EXTRACTS_HEADER, build_rules, looks_like_mcq

# A follow-up is short, and says nothing that could be searched on its own.
_FOLLOW_UP_WORDS = 6
_FOLLOW_UP = re.compile(
    r"^\s*(?:why|how|and|but|so|what about|how about|explain further|go on|more|"
    r"in more detail|for plants|and in plants|really|when|where|which one|says who)\b",
    re.IGNORECASE)
# Something that reads like a question of its own, however short.
_STANDALONE = re.compile(r"\b(?:define|state|name|describe|explain|calculate|outline|"
                         r"suggest|compare|identify|list|give|draw|sketch)\b", re.IGNORECASE)
# 'Calculate 0.60 x 9.81 / 0.80' -- an expression worth evaluating in Python.
_ARITHMETIC = re.compile(r"[-+0-9.\s()×÷*/^⁰-ⁿ]{6,}")

@dataclass
class Answer:
    """What a finished reply carries. The grade travels with it, always."""
    text: str
    coverage: Coverage
    citations: list[str] = field(default_factory=list)
    chunk_ids: list[str] = field(default_factory=list)
    top_similarity: float = 0.0
    used_correction: bool = False
    dropped_turns: int = 0
    dropped_sources: int = 0
    prompt_tokens: int = 0
    computed: list[str] = field(default_factory=list)   # arithmetic Python did, not the model

def is_follow_up(question: str, has_history: bool) -> bool:
    """Conservative on purpose: a false positive pollutes the retrieval query."""
    if not has_history:
        return False
    words = question.split()
    if len(words) > _FOLLOW_UP_WORDS:
        return False
    # An explicit follow-up opener wins: 'explain further' starts with a command word and
    # is still a follow-up, while 'Explain how water moves up the xylem' is not.
    if _FOLLOW_UP.match(question):
        return True
    if _STANDALONE.search(question):
        return False
    return len(words) <= 2

def search_query(question: str, history: list[Turn]) -> str:
    """What actually gets embedded."""
    previous = next((t.content for t in reversed(history) if t.role == "user"), None)
    if previous and is_follow_up(question, bool(history)):
        return f"{previous} {question}"
    return question

def compute(question: str, hits) -> list[str]:
    """Do the arithmetic the question asks for, in Python.

    Only an expression the student actually wrote is evaluated. The tutor is not trying
    to solve the physics -- it is making sure that when a number is quoted, a machine
    produced it.
    """
    out: list[str] = []
    figures = calc.requested_figures(question)
    for candidate in _ARITHMETIC.findall(question):
        if not re.search(r"\d\s*[-+*/×÷^]\s*\d", candidate):
            continue
        result = calc.try_evaluate(candidate.strip(" .:"), question)
        if result is not None:
            shown = calc.format_sig(result.value, figures) if figures else result.text
            out.append(f"{result.expression} = {shown}")
    return out

class Tutor:
    def __init__(self, retriever: Retriever, llm, settings: Settings | None = None) -> None:
        self.retriever = retriever
        self.llm = llm
        self.settings = settings or get_settings()

    def build(self, question: str, subject: Subject,
              history: list[Turn] | None = None) -> tuple[Budget, Retrieval, list[str]]:
        """Everything up to the moment of generation, with nothing generated yet."""
        history = list(history or [])[-self.settings.history_turns * 2:]
        retrieval = self.retriever.retrieve(search_query(question, history), subject)
        hits = retrieval.hits

        system = build_rules(subject, retrieval.coverage, is_mcq=looks_like_mcq(hits))
        sources = [f"[{i}]\n{h.text}" for i, h in enumerate(hits, start=1)]
        if sources:
            system = f"{system}\n\n{EXTRACTS_HEADER}"

        numbers = compute(question, hits)
        asked = question
        if numbers:
            asked = (f"{question}\n\n(Arithmetic, evaluated in Python -- use these numbers "
                     f"and do not recompute them: {'; '.join(numbers)})")

        count = getattr(self.retriever.embedder, "count_tokens", None)
        budget = fit(system, sources, asked, history, self.settings.num_ctx,
                     self.settings.answer_tokens, count=approx_tokens if count is None else None)
        return budget, retrieval, numbers

    def stream(self, question: str, subject: Subject,
               history: list[Turn] | None = None) -> Iterator[str | Answer]:
        """Yield the answer as it is written, then one Answer with the grade and sources."""
        budget, retrieval, numbers = self.build(question, subject, history)
        chunks: list[str] = []
        for piece in self.llm.stream(budget.messages):
            chunks.append(piece)
            yield piece
        yield Answer(
            text="".join(chunks).strip(),
            coverage=retrieval.coverage,
            citations=retrieval.citations,
            chunk_ids=[h.id for h in retrieval.hits],
            top_similarity=round(retrieval.top_similarity, 4),
            used_correction=retrieval.used_correction,
            dropped_turns=budget.dropped_turns,
            dropped_sources=budget.dropped_sources,
            prompt_tokens=budget.tokens,
            computed=numbers)

    def ask(self, question: str, subject: Subject,
            history: list[Turn] | None = None) -> Answer:
        answer = None
        for piece in self.stream(question, subject, history):
            if isinstance(piece, Answer):
                answer = piece
        return answer

def get_tutor(settings: Settings | None = None) -> Tutor:
    from ..retrieve.retriever import get_retriever
    from .llm import get_llm
    settings = settings or get_settings()
    return Tutor(get_retriever(settings), get_llm(settings), settings)
