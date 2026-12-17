"""Biology, 9700. A semicolon ends a creditable point.

    form the spindle ;
    attach to the centromeres of the chromosomes ;
    any two from:
    A spindle fibres
    I 'pulls the chromosome'

'any two from:' is a cap on a list, not a list of its own, and A / I / R are rulings on
the points around them -- accept, ignore, reject. None of the four is a mark point, and
promoting one into a point hands the student a mark the examiner would not give.

Because the semicolon says where a point ends, a line without one is a line the
typesetter broke, however short it is.
"""
from __future__ import annotations

import re

from ...models import MarkPoint, MarkRow
from .base import RawRow, never, rejoin

_CAP = re.compile(r"^\s*(?:any|max(?:imum)?)\b[^:]{0,24}:?\s*$", re.IGNORECASE)
# 'A ...' accept, 'I ...' ignore, 'R ...' reject, 'AW' alternative wording, 'ora' reverse.
# Two things keep ordinary wording out of this. The body has to start with a word, so
# 'A = T = 30% so A + T = 60%' stays the working it is; and the single-letter codes are
# matched in upper case only, so 'a shared pair of electrons' is not an accept ruling.
# Either mistake hides a mark point inside the guidance.
_RULING = re.compile(r"^(A|I|R|AW|AVP)\b[\s:.]+(?=[A-Za-z(‘’'])(.*)$")
_RULING_WORD = re.compile(r"^(accept|ignore|reject|allow|do not allow|condone|ora)\b[\s:.]+"
                          r"(?=[A-Za-z(‘’'])(.*)$", re.IGNORECASE)
_MARKS = re.compile(r"(\d{1,2})")

def _ends_point(text: str, full: bool) -> bool:
    # A cap is a complete line of its own: 'any three from:' introduces the points under
    # it, so it must not run on into the first of them.
    return text.rstrip().endswith(";") or bool(_CAP.match(text.lstrip()))

def _ruling(text: str):
    return _RULING.match(text) or _RULING_WORD.match(text)

def starts_own(text: str) -> bool:
    text = text.lstrip()
    return bool(_CAP.match(text) or _ruling(text))

def parse_row(raw: RawRow) -> MarkRow:
    points: list[MarkPoint] = []
    guidance: list[str] = []
    pending: list[str] = []          # caps read before the points they cap
    answer_lines = rejoin(raw.answer, _ends_point, starts_own)
    for text in answer_lines:
        text = text.strip()
        if not text:
            continue
        if _CAP.match(text):
            # 'any two from:' governs the points under it, so it travels with the first of
            # them. It is not itself a point, and it is not the Guidance column either.
            pending.append(text)
            continue
        if (m := _ruling(text)):
            kind, body = m[1].upper(), m[2].strip()
            target = points[-1] if points else None
            if target is None:
                guidance.append(text)
            elif kind in ("A", "ACCEPT", "ALLOW"):
                target.alternatives.append(body)
            else:
                target.notes.append(text)
            continue
        # A line can hold more than one point; the semicolon is what separates them.
        for piece in text.split(";"):
            piece = piece.strip()
            if piece:
                points.append(MarkPoint(text=piece, notes=list(pending)))
                pending = []
    if pending and points:
        points[-1].notes.extend(pending)
    elif pending:
        guidance.extend(pending)
    marks = int(m[1]) if (m := _MARKS.search(raw.marks_text())) else 0
    return MarkRow(id=raw.id, marks=marks, answer_lines=answer_lines, points=points,
                   guidance=guidance + rejoin(raw.guidance, never, starts_own))
