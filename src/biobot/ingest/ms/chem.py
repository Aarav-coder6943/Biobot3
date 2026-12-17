"""Chemistry, 9701. One tick, one mark, and a Guidance column beside the answer.

    ratio 3 : 1 OK                      | 2 |
    (35)Cl and (37)Cl occur 3 : 1 OK    |   | allow [Ar] 3d6

Biology has no Guidance column, which is exactly why it has to be carried here rather
than folded into the answer: 'allow [Ar] 3d6' widens what earns the mark and 'do not
allow a fragment that has gained two H atoms' narrows it. Dropping the column loses
half of what the examiner actually credits.

The tick plays the part the semicolon plays in biology, so a line without one carries
on. The Guidance column has no tick and nothing else to go on but the column edge.
"""
from __future__ import annotations

import re

from ...models import MarkPoint, MarkRow
from .base import RawRow, never, rejoin

TICKS = ("✓", "✔", "√")
_CAP = re.compile(r"^\s*(?:any|max(?:imum)?)\b[^:]{0,24}:?\s*$", re.IGNORECASE)
# Two patterns, because the case matters and only for the short ones. 'A', 'I' and 'R'
# are rulings; 'a' is the article, and a case-blind match turns 'a shared pair of
# electrons in which both' into an accept ruling and loses the mark point.
_RULING_CODE = re.compile(r"^(A|I|R|AW|AVP)\b[\s:.]+(?=[A-Za-z(‘’'])")
_RULING_WORD = re.compile(r"^(?:do not allow|not allowed|allow|accept|ignore|reject|"
                          r"condone|ecf|ora)\b[\s:.]+(?=\S)", re.IGNORECASE)
_MARKS = re.compile(r"(\d{1,2})")

def _strip_tick(text: str) -> str:
    out = text
    for tick in TICKS:
        out = out.replace(tick, " ")
    return re.sub(r"\s+", " ", out).strip()

def _ends_point(text: str, full: bool) -> bool:
    return any(tick in text for tick in TICKS) or bool(_CAP.match(text.lstrip()))

def starts_own(text: str) -> bool:
    text = text.lstrip()
    return bool(_CAP.match(text) or _RULING_CODE.match(text) or _RULING_WORD.match(text))

def parse_row(raw: RawRow) -> MarkRow:
    points: list[MarkPoint] = []
    pending: list[str] = []          # 'any two from:' caps the points under it
    answer_lines = rejoin(raw.answer, _ends_point, starts_own)
    guidance = rejoin(raw.guidance, never, starts_own)
    for text in answer_lines:
        text = text.strip()
        if not text:
            continue
        if any(tick in text for tick in TICKS):
            body = _strip_tick(text)
            if body:
                points.append(MarkPoint(text=body, notes=list(pending)))
                pending = []
            continue
        if _CAP.match(text):
            pending.append(text)
            continue
        if _RULING_CODE.match(text) or _RULING_WORD.match(text):
            if points:
                points[-1].notes.append(text)
            else:
                guidance.insert(0, text)
            continue
        # No tick and not a ruling: a point the typesetter left unticked. Keep the wording
        # as a point rather than lose it.
        points.append(MarkPoint(text=text, notes=list(pending)))
        pending = []
    if pending and points:
        points[-1].notes.extend(pending)
    marks = int(m[1]) if (m := _MARKS.search(raw.marks_text())) else len(points)
    return MarkRow(id=raw.id, marks=marks, answer_lines=answer_lines, points=points,
                   guidance=guidance)
