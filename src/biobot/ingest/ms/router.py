"""Pick the parser by what the table actually looks like, not by the syllabus number.

The subject is a good guess and a bad rule: a compilation mixes papers, and a scheme is
occasionally typeset in another subject's house style. The layout is on the page -- a
Key column, a Guidance column, codes in the Marks column, semicolons in the answers --
so the layout decides, and the subject only breaks a tie.
"""
from __future__ import annotations

import re

from ...models import AnyCode, MarkRow, MarkScheme, MsFormat, PaperType, Subject
from ..extract import Document
from . import bio, chem, mcq, phys
from .base import MsRows, find_rows

_CODE_CELL = re.compile(r"\b[BMAC]\s?\d\b")
_SUBJECT_FORMAT = {Subject.BIOLOGY: MsFormat.BIO,
                   Subject.CHEMISTRY: MsFormat.CHEM,
                   Subject.PHYSICS: MsFormat.PHYS}

def detect_format(rows: MsRows, subject: Subject | None, paper_type: PaperType | None) -> MsFormat:
    if paper_type is PaperType.MCQ or any("key" in h.lower() for h in rows.header):
        return MsFormat.MCQ
    if rows.has_guidance:
        return MsFormat.CHEM
    marks_cells = " ".join(row.marks_text() for row in rows.rows)
    if _CODE_CELL.search(marks_cells):
        return MsFormat.PHYS
    answers = " ".join(c.text for row in rows.rows for c in row.answer)
    if any(tick in answers for tick in chem.TICKS):
        return MsFormat.CHEM
    if ";" in answers:
        return MsFormat.BIO
    return _SUBJECT_FORMAT.get(subject, MsFormat.BIO)

def parse_mark_scheme(doc: Document, code: AnyCode | None, subject: Subject | None,
                      paper_type: PaperType | None) -> MarkScheme:
    """One mark scheme, whichever of the four layouts it is in."""
    if paper_type is PaperType.MCQ:
        rows, warnings = mcq.parse_keys(doc)
        scheme = MarkScheme(source=doc.source, code=code, format=MsFormat.MCQ,
                            page_count=doc.page_count, rows=rows)
        scheme.warnings = warnings
        return scheme

    found = find_rows(doc)
    fmt = detect_format(found, subject, paper_type)
    if fmt is MsFormat.MCQ:
        rows, warnings = mcq.parse_keys(doc)
        scheme = MarkScheme(source=doc.source, code=code, format=fmt,
                            page_count=doc.page_count, rows=rows)
        scheme.warnings = found.warnings + warnings
        return scheme

    parser = {MsFormat.BIO: bio, MsFormat.CHEM: chem, MsFormat.PHYS: phys}[fmt]
    rows: dict[str, MarkRow] = {}
    warnings = list(found.warnings)
    for raw in found.rows:
        row = parser.parse_row(raw)
        if row.id in rows:
            warnings.append(f"{doc.source}: {row.id} appears twice in the mark scheme; "
                            "the second one was kept")
        if row.marks == 0 and row.points:
            warnings.append(f"{doc.source}: {row.id} has mark points but the Marks column "
                            f"could not be read ({raw.marks_text() or 'empty'})")
        rows[row.id] = row
    scheme = MarkScheme(source=doc.source, code=code, format=fmt,
                        page_count=doc.page_count, rows=rows)
    scheme.warnings = warnings
    return scheme
