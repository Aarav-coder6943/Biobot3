"""Assemble the system prompt from the Markdown rule files.

The rules are Markdown on purpose: a teacher should be able to change how the tutor
answers without touching Python. What a prompt may not do is relax the grade. The
retriever has already decided whether the papers cover the question, and the coverage
file for that grade goes into every prompt -- a rule file that said "if you are unsure,
write your best mark-scheme style answer" would undo the whole corrective loop, so the
grade's own words are added last and are not a file the subject files can override.

Order: common.md, then the subject file, then mcq.md when the hit is a multiple-choice
question.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ..models import ChunkKind, Coverage, Subject

PROMPTS = Path(__file__).parent / "prompts"

@lru_cache(maxsize=32)
def rules(name: str) -> str:
    path = PROMPTS / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"missing prompt file: {path}")
    return path.read_text(encoding="utf-8").strip()

EXTRACTS_HEADER = "EXTRACTS"
NO_EXTRACTS = "(no extracts: the papers do not cover this question)"

def source_block(hits) -> str:
    """The extracts, numbered so the model can cite [1], [2] and the UI can match them."""
    if not hits:
        return NO_EXTRACTS
    out = []
    for i, hit in enumerate(hits, start=1):
        kind = hit.metadata.get("kind")
        tag = {ChunkKind.CORRECTION.value: " (an approved correction, written by a teacher)",
               ChunkKind.NOTES.value: " (the student's own notes, not a mark scheme)",
               ChunkKind.EXEMPLAR.value: " (a worked example, not a mark scheme)"}.get(kind, "")
        out.append(f"[{i}]{tag}\n{hit.text}")
    return "\n\n".join(out)

def build_rules(subject: Subject, coverage: Coverage, is_mcq: bool = False) -> str:
    """The rules alone, with no extracts section.

    The tutor needs this on its own because the extracts have to go through the token
    budget separately -- and because when the grade is "not covered" there is no extracts
    section at all, rather than an empty one with a heading over it.
    """
    parts = [rules("common").format(subject=subject.value,
                                    coverage=rules(f"coverage_{coverage.value}")),
             rules(subject.value)]
    if is_mcq:
        parts.append(rules("mcq"))
    return "\n\n".join(parts)

def build_system_prompt(subject: Subject, coverage: Coverage, hits, is_mcq: bool = False) -> str:
    """The whole prompt, extracts included. Used where the budget is not in play."""
    prompt = build_rules(subject, coverage, is_mcq)
    if not hits:
        return prompt
    return f"{prompt}\n\n{EXTRACTS_HEADER}\n\n{source_block(hits)}"

def looks_like_mcq(hits) -> bool:
    return any(h.metadata.get("paper_type") == "mcq" for h in hits)
