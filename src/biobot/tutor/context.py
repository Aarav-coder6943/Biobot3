"""Fit the prompt inside the window, deliberately.

Ollama silently cuts an over-long prompt from the front. In a RAG prompt the front is
the system prompt, so overflow deletes the tutor's instructions first and then answers
confidently without them. A measured 1142-token prompt in a 512-token window came back
answered from its last 258 tokens -- fluent, grounded in nothing, and with no error
anywhere to say so.

So the budget is enforced here instead, and what gets sacrificed is chosen:

    the system prompt and the current question are never cut
    the oldest conversation turns go first
    then the lowest-ranked source
    a single source too big on its own keeps its head (citation, question) and its tail
    (the mark scheme) and loses the middle

The token count is an upper bound, never an estimate that might be low: measured
against MiniLM on the fixtures the worst case was 1.83 word-pieces per word, so 2.0 per
word cuts early sometimes and overruns never. A real tokenizer is used when one is
passed in.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

# A standing upper bound on word-pieces per whitespace-separated word.
_TOKENS_PER_WORD = 2.0

def approx_tokens(text: str) -> int:
    return int(len(text.split()) * _TOKENS_PER_WORD) + 2

@dataclass
class Turn:
    role: str          # "user" or "assistant"
    content: str

@dataclass
class Budget:
    """What came out of fitting, and what it cost."""
    system: str
    question: str
    history: list[Turn] = field(default_factory=list)
    dropped_turns: int = 0
    dropped_sources: int = 0
    trimmed_sources: int = 0
    tokens: int = 0

    @property
    def messages(self) -> list[dict[str, str]]:
        return ([{"role": "system", "content": self.system}]
                + [{"role": t.role, "content": t.content} for t in self.history]
                + [{"role": "user", "content": self.question}])

def _trim_middle(text: str, limit: int, count: Callable[[str], int]) -> str:
    """Keep the head and the tail, lose the middle. The head is the citation and the
    question; the tail is the mark scheme. The middle is context, and context is what a
    source can most afford to lose."""
    if count(text) <= limit:
        return text
    lines = text.splitlines()
    head, tail, used = [], [], 0
    marker = "    [...]"
    budget = limit - count(marker)
    i, j = 0, len(lines) - 1
    while i <= j:
        if len(head) <= len(tail):
            cost = count(lines[i])
            if used + cost > budget:
                break
            head.append(lines[i]); used += cost; i += 1
        else:
            cost = count(lines[j])
            if used + cost > budget:
                break
            tail.insert(0, lines[j]); used += cost; j -= 1
    return "\n".join(head + [marker] + tail)

def fit(system_without_sources: str, sources: list[str], question: str,
        history: list[Turn], num_ctx: int, answer_tokens: int,
        count: Callable[[str], int] | None = None) -> Budget:
    """Build the biggest prompt that still leaves room for the answer."""
    count = count or approx_tokens
    limit = max(256, num_ctx - answer_tokens)

    fixed = count(system_without_sources) + count(question)
    budget = Budget(system=system_without_sources, question=question, history=list(history))

    kept_sources = list(sources)
    kept_history = list(history)

    def total() -> int:
        body = system_without_sources + "\n\n" + "\n\n".join(kept_sources)
        return count(body) + count(question) + sum(count(t.content) for t in kept_history)

    # 1. the oldest conversation turns go first: they are the least load-bearing thing
    #    in the prompt, and the student can always ask again.
    while kept_history and total() > limit:
        kept_history.pop(0)
        budget.dropped_turns += 1
    # 2. then the lowest-ranked source.
    while len(kept_sources) > 1 and total() > limit:
        kept_sources.pop()
        budget.dropped_sources += 1
    # 3. a single source too big on its own loses its middle rather than all of it.
    if kept_sources and total() > limit:
        room = limit - fixed
        kept_sources[0] = _trim_middle(kept_sources[0], max(64, room), count)
        budget.trimmed_sources += 1
    if not kept_sources and sources:
        budget.dropped_sources = len(sources)

    budget.history = kept_history
    budget.system = system_without_sources + ("\n\n" + "\n\n".join(kept_sources)
                                              if kept_sources else "")
    budget.tokens = count(budget.system) + count(question) + sum(
        count(t.content) for t in kept_history)
    return budget
