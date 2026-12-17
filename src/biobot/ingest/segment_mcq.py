"""A multiple-choice paper. Paper 1, components 11 to 13.

A different shape from a written paper and so a different reader: there are no mark
tags, no parts and no stem chain. Every question is worth one mark and is its own leaf,
so forcing it through the written-paper event parser would mean teaching that parser
that a part can close without a mark -- which is the one rule holding it together.

What comes out is still a Question with a Part, because everything downstream -- link,
chunk, store, retrieve -- should not have to know which kind of paper it is reading.
The Part carries the options; link.py writes the key onto it from the mark scheme.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import FigureRef, Part, Question
from .extract import Document, Line, Role

_NUMBER = re.compile(r"^(\d{1,2})\.?$")
_OPTION = re.compile(r"^([A-D])[).]?$")
_MARGIN_SLACK = 6.0
OPTIONS = ("A", "B", "C", "D")

@dataclass
class McqReport:
    warnings: list[str] = field(default_factory=list)
    questions: int = 0

@dataclass
class _Open:
    number: int
    page: int
    stem: list[str] = field(default_factory=list)
    options: dict[str, list[str]] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    figures: list[FigureRef] = field(default_factory=list)
    end_page: int = 0

def _margin(doc: Document) -> float:
    xs = [l.x0 for p in doc.pages for l in p.lines
          if l.bold and _NUMBER.match(l.text.strip())]
    return min(xs) if xs else 0.0

def _finish(open_q: _Open, report: McqReport) -> Question | None:
    options = {k: " ".join(v).strip() for k, v in open_q.options.items()}
    options = {k: v for k, v in options.items() if v}
    stem = " ".join(open_q.stem).strip()
    missing = [k for k in OPTIONS if k not in options]
    if missing:
        # Four options are what makes it a multiple-choice question. Three is a misread,
        # and a misread question is worse than a missing one: the key would land on the
        # wrong option. Say so and drop it.
        report.warnings.append(
            f"Q{open_q.number}: option(s) {', '.join(missing)} were not found, so the "
            "question was not indexed")
        return None
    if not stem:
        report.warnings.append(f"Q{open_q.number}: no question text above the options, "
                               "so the question was not indexed")
        return None
    part = Part(
        id=str(open_q.number),
        label_path=[],
        text=stem,
        marks=1,
        command_word=None,
        stem_chain=[],
        start_page=open_q.page,
        end_page=max(open_q.end_page, open_q.page),
        options=options,
    )
    return Question(number=open_q.number, stem=stem, parts=[part],
                    start_page=open_q.page, end_page=max(open_q.end_page, open_q.page),
                    figures=open_q.figures)

def segment_mcq(doc: Document) -> tuple[list[Question], McqReport]:
    report = McqReport()
    margin = _margin(doc)
    questions: list[Question] = []
    open_q: _Open | None = None
    letter: str | None = None
    expect = 1

    for page in doc.pages:
        for line in page.lines:
            text = line.text
            if not text or line.role is Role.ANSWER_SPACE:
                continue
            if line.role is Role.CAPTION and open_q is not None:
                open_q.figures.append(FigureRef(label=text, page=line.page))
                continue
            if line.role is Role.FIGURE_LABEL:
                continue                      # printed on the diagram, not part of the stem

            if (m := _NUMBER.match(text)) and line.bold and line.x0 <= margin + _MARGIN_SLACK \
                    and int(m[1]) == expect:
                if open_q is not None and (q := _finish(open_q, report)):
                    questions.append(q)
                expect += 1
                open_q, letter = _Open(number=int(m[1]), page=line.page), None
                continue
            if open_q is None:
                continue                      # the cover page and the instructions

            open_q.end_page = max(open_q.end_page, line.page)
            if (m := _OPTION.match(text)) and line.bold and line.x0 > margin + _MARGIN_SLACK:
                letter = m[1]
                open_q.options.setdefault(letter, [])
                open_q.order.append(letter)
                continue
            if letter is None:
                open_q.stem.append(text)
            else:
                open_q.options[letter].append(text)

    if open_q is not None and (q := _finish(open_q, report)):
        questions.append(q)
    report.questions = len(questions)
    return questions, report
