"""Revision notes. Sections, not Paper -> Question -> Part.

Notes have no question numbers and no marks, so the whole event parser is the wrong
reader for them. What they do have is headings, and a heading is set larger than the
body text around it. The sizes above the body size become the levels, so a paragraph
keeps the path it was filed under -- 'Transport in plants > Phloem loading' -- and a
chunk about loading still says what it is about when it is retrieved on its own.

PDF only. A .docx is a warning, not a converter project.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .extract import Document, Role

# A heading is set at least this much larger than the body text.
_STEP = 0.6
# Roughly a paragraph: short enough to retrieve precisely, long enough to mean something.
_CHUNK_CHARS = 900

@dataclass
class Section:
    heading_path: list[str]
    text: str
    start_page: int
    end_page: int

    @property
    def title(self) -> str:
        return " > ".join(self.heading_path) if self.heading_path else "(untitled)"

@dataclass
class NotesReport:
    sections: int = 0
    warnings: list[str] = field(default_factory=list)

def _body_size(doc: Document) -> float:
    """The size most of the words are set in. Everything larger is a heading."""
    weight: Counter[float] = Counter()
    for page in doc.pages:
        for line in page.lines:
            if line.role is Role.TEXT:
                weight[round(line.size, 1)] += len(line.text)
    return weight.most_common(1)[0][0] if weight else 0.0

def _levels(doc: Document, body: float) -> dict[float, int]:
    """Heading sizes, largest first, mapped to depth 0, 1, 2..."""
    sizes = sorted({round(l.size, 1) for p in doc.pages for l in p.lines
                    if l.role is Role.TEXT and l.size >= body + _STEP}, reverse=True)
    return {size: depth for depth, size in enumerate(sizes)}

def _split(text: str) -> list[str]:
    """Break a long section on paragraph joins, never mid-sentence."""
    if len(text) <= _CHUNK_CHARS:
        return [text]
    out, current = [], ""
    for sentence in text.replace(". ", ".\n").split("\n"):
        if current and len(current) + len(sentence) > _CHUNK_CHARS:
            out.append(current.strip())
            current = ""
        current += sentence + " "
    if current.strip():
        out.append(current.strip())
    return out

def segment_notes(doc: Document) -> tuple[list[Section], NotesReport]:
    report = NotesReport()
    body = _body_size(doc)
    levels = _levels(doc, body)
    if not levels:
        report.warnings.append(
            f"{doc.source}: no headings were found -- every line is the same size -- so the "
            "notes were indexed as one unbroken section")

    path: list[str] = []
    buffer: list[str] = []
    start = end = doc.pages[0].number if doc.pages else 1
    sections: list[Section] = []

    def flush() -> None:
        text = " ".join(buffer).strip()
        if text:
            for piece in _split(text):
                sections.append(Section(list(path), piece, start, end))
        buffer.clear()

    for page in doc.pages:
        for line in page.lines:
            if line.role is not Role.TEXT or not line.text:
                continue
            depth = levels.get(round(line.size, 1))
            if depth is not None and len(line.text) < 120:
                flush()
                del path[depth:]
                path.append(line.text.strip())
                start = end = line.page
                continue
            if not buffer:
                start = line.page
            end = line.page
            buffer.append(line.text)
    flush()
    report.sections = len(sections)
    return sections, report
