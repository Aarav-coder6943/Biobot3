"""Multiple choice. A grid of keys, printed in two pairs of columns to save paper.

    Question | Key | Question | Key
    1        | A   | 21       | C
    2        | D   | 22       | D

The value is a letter, not a mark point. link.py writes it onto the part, and from then
on it is the one thing a multiple-choice answer is scored against: a fluent explanation
with the wrong letter is a failed answer.
"""
from __future__ import annotations

import re

from ...models import MarkRow
from ..extract import Document

_KEY = re.compile(r"^[A-D]$")
_NUMBER = re.compile(r"^(\d{1,2})$")
_HEADER = ("question", "key", "qn", "q", "answer")

def parse_keys(doc: Document) -> tuple[dict[str, MarkRow], list[str]]:
    """Read every Question / Key pair on every page."""
    rows: dict[str, MarkRow] = {}
    warnings: list[str] = []
    for page in doc.pages:
        for table in page.tables:
            header = [h.lower().strip() for h in table.header]
            if not header or not any(h.startswith(_HEADER) for h in header if h):
                continue
            # Walk the cells in reading order: a number is a question, and the next letter
            # after it is its key, whichever of the repeated column pairs they sit in.
            pending: str | None = None
            for line in sorted((l for l in page.lines if l.table == table.index and l.text),
                               key=lambda l: (round(l.y0, 1), l.x0)):
                text = line.text.strip()
                if text.lower() in _HEADER:
                    continue
                if (m := _NUMBER.match(text)):
                    if pending is not None:
                        warnings.append(f"{doc.source}: question {pending} has no key beside it")
                    pending = m[1]
                elif _KEY.match(text) and pending is not None:
                    if pending in rows and rows[pending].key != text:
                        warnings.append(f"{doc.source}: question {pending} is given two "
                                        f"different keys, {rows[pending].key} and {text}")
                    rows[pending] = MarkRow(id=pending, marks=1, answer_lines=[text], key=text)
                    pending = None
            if pending is not None:
                warnings.append(f"{doc.source}: question {pending} has no key beside it")
    if not rows:
        warnings.append(f"{doc.source}: no Question / Key grid was found, so no answers "
                        "could be read from this mark scheme")
    return rows, warnings
