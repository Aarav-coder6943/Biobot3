"""Attach each mark-scheme row to the question part it marks.

Two routes in. A normal paper pairs by file name -- 9700_s22_qp_22 and 9700_s22_ms_22
share the pair key 9700_s22_22 -- and then matches on the part id. A compilation has its
own numbering, which belongs to nobody: its question 1 was question 4 of another paper.
What it does print is the source tag, [9700/22/F/M/17 Q4], captured at segment time, so
compiled 1(b)(i) resolves to 4(b)(i) in the m17 scheme.

Three lists come back every time: rows with no part, parts with no row, and parts whose
marks disagree with their row. None of them is silently dropped to make the counts
match -- a disagreement means one of the two parsers misread the paper, and that is
worth knowing before a student is told what earns the mark.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import MarkScheme, Paper, Part, make_part_id, parse_part_id

# The source tag a compilation prints: 9700/22/F/M/17 Q4.
_REF = re.compile(r"(\d{4})\s*/\s*(\d{1,2})\s*/\s*([A-Z]{1,3})\s*/\s*([A-Z]{1,3})\s*/\s*(\d{2})"
                  r"(?:\s*Q\s*(\d{1,2}))?", re.IGNORECASE)

@dataclass
class LinkReport:
    linked: int = 0
    missing: list[str] = field(default_factory=list)      # part ids with no mark-scheme row
    unused: list[str] = field(default_factory=list)       # row ids no part claimed
    mismatched: list[str] = field(default_factory=list)   # part and row disagree on marks
    warnings: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not (self.missing or self.unused or self.mismatched)

def ref_question(ref: str | None) -> int | None:
    """The question number inside a compilation's source tag, when it prints one."""
    if not ref or not (m := _REF.search(ref)):
        return None
    return int(m[6]) if m[6] else None

def _row_id_for(part: Part, question_ref: str | None) -> str:
    """Which id the mark scheme will have filed this part under."""
    original = ref_question(question_ref)
    if original is None:
        return part.id
    _, labels = parse_part_id(part.id)
    return make_part_id(original, labels)

def link(paper: Paper, scheme: MarkScheme | None) -> LinkReport:
    """Copy the scheme onto the paper's parts, in place."""
    report = LinkReport()
    if scheme is None:
        report.missing = [p.id for p in paper.parts()]
        return report

    claimed: set[str] = set()
    for question in paper.questions:
        for part in question.parts:
            row_id = _row_id_for(part, question.ref)
            row = scheme.rows.get(row_id)
            if row is None:
                report.missing.append(part.id)
                continue
            claimed.add(row_id)
            report.linked += 1
            part.mark_points = row.points
            part.ms_text = "\n".join(row.answer_lines) or None
            part.ms_guidance = "\n".join(row.guidance) or None
            part.ms_codes = list(row.codes)
            if row.key is not None:
                if part.options and row.key not in part.options:
                    report.warnings.append(
                        f"{part.id}: the mark scheme says the key is {row.key}, which is not "
                        f"one of the options read from the paper ({', '.join(sorted(part.options))})")
                else:
                    part.key = row.key
            # The paper says what a part is worth and so does the scheme. They are two
            # independent reads of the same paper, so when they differ, one of them is
            # wrong -- and which one is not something to decide here.
            if row.marks != part.marks:
                report.mismatched.append(
                    f"{part.id}: the paper says {part.marks} mark(s), the mark scheme says {row.marks}")

    report.unused = sorted(set(scheme.rows) - claimed)
    return report
