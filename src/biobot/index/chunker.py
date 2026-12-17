"""One chunk per answerable part, with two texts.

This is the one trick the whole retrieval rests on. MiniLM reads 256 word-pieces and
silently ignores everything after them -- it does not warn, it does not error, the
vector simply comes back built from the first part of the text. Embed the whole chunk
and the mark scheme falls off the end: it would be in the store, shown to the model,
and invisible to search, with nothing anywhere saying so.

So each chunk carries two texts that are never swapped:

    text         what the model reads. The citation first, then the stem, the part, what
                 it is worth, the mark points and the guidance. Long on purpose.
    search_text  what gets embedded. The part's own words first, because they say what
                 is being asked, then as much surrounding context as still fits.

The id is the paper id plus the part id, so re-ingesting a paper updates its chunks
instead of inserting a second copy of each. The content hash covers the text and the
metadata, and it is what decides add, update, skip or delete -- never a distance between
embeddings, which would make a one-word correction look like a different chunk.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable

from ..models import Chunk, ChunkKind, Paper, Part, Question, Scalar

# MiniLM takes 256 word-pieces including its two special tokens. Two more are kept back
# so a tokenizer that counts slightly differently still cannot overflow.
SEARCH_TOKEN_LIMIT = 252

def _approx_tokens(text: str) -> int:
    """A standing upper bound, for when no real tokenizer is at hand. Measured against
    MiniLM on the fixtures, the worst case was 1.83 word-pieces per whitespace word, so
    2.0 cuts early sometimes and overruns never."""
    return int(len(text.split()) * 2) + 2

def trim_to_tokens(text: str, limit: int, count: Callable[[str], int]) -> str:
    """Cut text to fit, on a word boundary. Shortening by halves, then walking back a few
    words, keeps this to a handful of tokenizer calls rather than one per word."""
    if count(text) <= limit:
        return text
    words = text.split()
    low, high = 0, len(words)
    while low < high:
        mid = (low + high + 1) // 2
        if count(" ".join(words[:mid])) <= limit:
            low = mid
        else:
            high = mid - 1
    return " ".join(words[:low])

def citation(paper: Paper, question: Question, part: Part) -> str:
    """What the student is told to look up: 9700/22/M/J/22 Q3(b)(ii)."""
    label = question.ref.strip() if question.ref else paper.label
    return f"{label} Q{part.id}"

def _mark_scheme_block(part: Part) -> list[str]:
    if not (part.mark_points or part.ms_text):
        return []
    if part.options:
        return []          # a multiple-choice scheme is the key, and the key is above
    out = ["Mark scheme:"]
    for point in part.mark_points:
        out.append(f"- {point.text}")
        for alternative in point.alternatives:
            out.append(f"    also accept: {alternative}")
        for note in point.notes:
            out.append(f"    {note}")
    if not part.mark_points and part.ms_text:
        out.extend(f"- {line}" for line in part.ms_text.splitlines())
    if part.ms_codes:
        out.append(f"Marks: {' '.join(part.ms_codes)}")
    if part.ms_guidance:
        out.append(f"Guidance: {part.ms_guidance}")
    return out

def _table_block(question: Question) -> list[str]:
    out = []
    for table in question.tables:
        out.append("Table:")
        out.extend("  " + " | ".join(cell for cell in row) for row in table)
    return out

def llm_text(paper: Paper, question: Question, part: Part) -> str:
    """Everything the model should read about this part, citation first."""
    marks = f"[{part.marks} mark{'s' if part.marks != 1 else ''}]"
    lines = [f"{citation(paper, question, part)} {marks}"]
    for context in part.stem_chain:
        lines.append(context)
    lines.extend(_table_block(question))
    if part.text and part.text not in part.stem_chain:
        lines.append(f"{part.id}: {part.text}" if part.label_path else part.text)
    if part.options:
        lines.extend(f"  {letter}  {text}" for letter, text in sorted(part.options.items()))
        if part.key:
            lines.append(f"Key: {part.key}")
    if part.command_word:
        lines.append(f"Command word: {part.command_word}")
    for figure in question.figures:
        note = "an image, so no text inside it was read" if figure.kind.value == "raster" \
            else "a drawing"
        lines.append(f"{figure.label} is {note} and is shown with this question.")
    lines.extend(_mark_scheme_block(part))
    return "\n".join(lines)

def search_text(part: Part, count: Callable[[str], int]) -> str:
    """What gets embedded. The part's own words lead, because they say what is asked; the
    stem follows, nearest first, because the sentence just above a part is the one that
    gives it meaning. The cut is at the end, so the question is never the thing lost."""
    pieces = [part.text] if part.text else []
    pieces.extend(reversed(part.stem_chain))
    if part.options:
        pieces.extend(part.options.values())
    out = ""
    for piece in pieces:
        candidate = f"{out} {piece}".strip() if out else piece
        if count(candidate) > SEARCH_TOKEN_LIMIT:
            return trim_to_tokens(candidate, SEARCH_TOKEN_LIMIT, count) if not out else out
        out = candidate
    return out

def content_hash(text: str, metadata: dict[str, Scalar]) -> str:
    """Covers the text and the metadata, so a re-parse that changes either is seen."""
    payload = text + "\0" + "\0".join(f"{k}={metadata[k]}" for k in sorted(metadata)
                                      if k != "content_hash")
    return hashlib.sha256(payload.encode()).hexdigest()[:16]

def chunk_part(paper: Paper, question: Question, part: Part,
               count: Callable[[str], int]) -> Chunk:
    figure = next((f for f in question.figures if f.image), None)
    metadata = Chunk.clean_metadata({
        "paper_id": paper.paper_id,
        "part_id": part.id,
        "citation": citation(paper, question, part),
        "subject": paper.subject,
        "paper_type": paper.paper_type,
        "kind": ChunkKind.QUESTION_PAPER,
        "question": question.number,
        "marks": part.marks,
        "command_word": part.command_word,
        "section": question.section,
        "start_page": part.start_page,
        "end_page": part.end_page,
        "synthetic": paper.synthetic,
        "has_mark_scheme": bool(part.mark_points or part.ms_text),
        "has_table": bool(question.tables),
        "figure": figure.image if figure else None,
        "key": part.key,
    })
    text = llm_text(paper, question, part)
    metadata["content_hash"] = content_hash(text, metadata)
    return Chunk(id=f"{paper.paper_id}:{part.id}", text=text,
                 search_text=search_text(part, count), metadata=metadata)

def chunk_paper(paper: Paper, count: Callable[[str], int] | None = None) -> list[Chunk]:
    """One chunk per answerable part. Not per page, and not per paper."""
    count = count or _approx_tokens
    return [chunk_part(paper, question, part, count)
            for question in paper.questions for part in question.parts]

def chunk_notes(sections, source: str, subject, count: Callable[[str], int] | None = None
                ) -> list[Chunk]:
    """Notes keep their heading path, so a paragraph about loading still says it is about
    phloem when it is retrieved on its own."""
    count = count or _approx_tokens
    out = []
    for i, section in enumerate(sections):
        head = section.title
        text = f"{source} -- {head}\n{section.text}"
        metadata = Chunk.clean_metadata({
            "paper_id": source,
            "part_id": str(i),
            "citation": f"{source} ({head})",
            "subject": subject,
            "kind": ChunkKind.NOTES,
            "section": head,
            "start_page": section.start_page,
            "end_page": section.end_page,
            "synthetic": False,
            "has_mark_scheme": False,
        })
        metadata["content_hash"] = content_hash(text, metadata)
        out.append(Chunk(id=f"{source}:{i}", text=text,
                         search_text=trim_to_tokens(f"{head}. {section.text}",
                                                    SEARCH_TOKEN_LIMIT, count),
                         metadata=metadata))
    return out
