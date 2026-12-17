"""Physics, 9702. The Marks column holds codes, and the digits in them are the marks.

    p = F / A = (kg m s-2) / m2      | C1
    base units are kg m-1 s-2        | A1

C is the working, M the method, A the answer, B a mark standing on its own. The total is
the sum of the digits, so a row read as '0 marks' is a row whose codes were thrown away.
The codes are kept on the row as well: a student who gets C1 and not A1 has earned one
of the two marks, and both the tutor and the evals need to be able to say which.
"""
from __future__ import annotations

import re

from ...models import MarkPoint, MarkRow, marks_from_codes
from .base import RawRow, by_width, never, rejoin

_CODE = re.compile(r"\b([BMAC])\s?(\d)\b")
_PLAIN = re.compile(r"^\s*(\d{1,2})\s*$")

def _starts_own(text: str) -> bool:
    return bool(_CODE.match(text.strip()))

def _answer_lines(raw: RawRow, codes: list[str]) -> list[str]:
    """Where one point ends and the next begins.

    Physics marks nothing at the end of a line -- no ';', no tick -- so there is nothing
    in the wording to read, and the column edge on its own cannot do the job: measured on
    the fixtures, a line that had wrapped came as little as 1.5% short of the edge and a
    line that finished a point came as little as 2.7% short, so the two overlap and any
    threshold is wrong about something.

    What physics does have is one code per mark. The codes are stacked down the Marks
    cell rather than set level with the points they pay for, so they do not say where a
    point starts -- but they do say exactly how many points there are. So the count comes
    from the codes, and the geometry only has to rank the gaps: the lines that reached
    closest to the edge are the ones the typesetter broke, and just enough of them are
    joined to leave one line per code.
    """
    lines = raw.answer
    if not lines:
        return []
    if not codes:
        # A scheme that writes a plain total has nothing to count with: back to the edge.
        return rejoin(lines, by_width)
    joins = len(lines) - len(codes)
    if joins <= 0:
        # One printed line per code already. The edge would still call the first line of
        # 'torque = force x perpendicular distance between the lines of action' a wrap,
        # because it happens to fill the column, so it does not get a vote here.
        return [cell.text for cell in lines]
    # Rank every join that could be made -- a line can only be joined to the one after it,
    # so there are len(lines) - 1 of them -- and take the ones that look most like a wrap.
    ranked = sorted(range(len(lines) - 1), key=lambda i: lines[i].gap)
    chosen = set(ranked[:joins])
    out = [lines[0].text]
    for i, cell in enumerate(lines[1:]):
        if i in chosen:
            out[-1] = f"{out[-1]} {cell.text}".strip()
        else:
            out.append(cell.text)
    return [line for line in out if line]

def parse_row(raw: RawRow) -> MarkRow:
    cell = raw.marks_text()
    codes = [f"{m[1]}{m[2]}" for m in _CODE.finditer(cell)]
    if codes:
        marks = marks_from_codes(codes)
    elif (m := _PLAIN.match(cell.strip())):
        marks = int(m[1])                 # a physics scheme may still write a plain total
    else:
        marks = 0

    answer_lines = _answer_lines(raw, codes)
    points = [MarkPoint(text=line.strip()) for line in answer_lines if line.strip()]
    # The codes line up with the answer lines when there are as many of each, which is the
    # normal layout. When they do not, the codes stay on the row and no point claims one.
    if len(codes) == len(points):
        for point, code in zip(points, codes):
            point.notes.append(code)
    return MarkRow(id=raw.id, marks=marks, answer_lines=answer_lines, points=points,
                   guidance=rejoin(raw.guidance, never, _starts_own), codes=codes)
