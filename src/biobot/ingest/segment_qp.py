"""A written question paper, read as a stream of layout events.

Not one regular expression over the page. A Cambridge paper is a sequence of things
that happen in a particular order, and the tree falls out of the order:

    QUESTION   a bold number alone at the left margin, and the next number in sequence
    LABEL      (a), (b), (i), (ii) -- where some text starts
    MARK       [2] or (2 marks) -- where an answerable part ends
    TOTAL      [Total: 7] -- where a question ends
    REF        [9700/22/F/M/17 Q4] -- which real paper a compiled question came from
    TEXT       everything else

The rule that does the real work:

    A part is a leaf exactly when a mark tag closes it.

Labels only say where text starts; marks say what is answerable. So

    (b) context...  (i) ... [2]  (ii) ... [3]

is a group (b) with two leaves, 3(b)(i) and 3(b)(ii), each carrying the question stem
and the group text above it as context -- with no guessing about what (b) "probably" is.

The sequence check on question numbers is what stops '24 cm3 of oxygen was collected'
from opening question 24. An ambiguous boundary is reported as a warning, never patched
over with a guess.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from ..models import Part, Question, detect_command_word, make_part_id
from .extract import Document, Line, Page, Role

# "(a)", "(ii)", "(a)" with the bracket already eaten by the extractor, "a)".
_LABEL = re.compile(r"^\(?\s*([a-z]{1,5}|\d{1,2})\s*\)$", re.IGNORECASE)
_NUMBER = re.compile(r"^(\d{1,2})\.?$")
_MARK_END = re.compile(r"[\[(]\s*(\d{1,2})\s*(?:marks?)?\s*[\])]\s*$", re.IGNORECASE)
# A compilation prints where it took the question from: 9700/22/F/M/17 Q4.
_REF = re.compile(r"(\d{4}\s*/\s*\d{1,2}\s*/\s*[A-Z]{1,3}\s*/\s*[A-Z]{1,3}\s*/\s*\d{2})\s*(?:Q\s*(\d{1,2}))?",
                  re.IGNORECASE)
_ROMAN = re.compile(r"^[ivxl]+$")
_ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50}

# A label counts as "at the left margin" within this many points of it.
_MARGIN_SLACK = 6.0
# A label one level in from another is at least this much further right.
_INDENT = 8.0

class Event(str, Enum):
    QUESTION = "question"
    LABEL = "label"
    MARK = "mark"
    TOTAL = "total"
    REF = "ref"
    TEXT = "text"
    FIGURE = "figure"

@dataclass
class _Node:
    """A label that is open: text has started under it but no mark has closed it yet."""
    label: str
    x0: float
    page: int
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.lines).strip()

@dataclass
class SegmentReport:
    warnings: list[str] = field(default_factory=list)
    questions: int = 0
    parts: int = 0

def roman_value(word: str) -> int | None:
    """'iii' -> 3. None when the word is not a roman numeral."""
    if not _ROMAN.fullmatch(word):
        return None
    total, previous = 0, 0
    for ch in reversed(word):
        value = _ROMAN_VALUES[ch]
        total = total - value if value < previous else total + value
        previous = max(previous, value)
    return total

def _next_letter(previous: str | None) -> str:
    return "a" if previous is None else chr(ord(previous[-1]) + 1)

def label_kind(word: str, previous: str | None, deeper: bool) -> str:
    """'i', 'v' and 'x' are both letters and roman numerals, and Cambridge uses both.

    Position settles it: a label that is indented past the one above it opens a new,
    deeper level, and a deeper level after a lettered one is numbered in roman. At the
    same level, the question is only whether this continues the letter sequence -- after
    (h) comes (i) the letter, after (b)(i) comes (b)(ii) the numeral.
    """
    word = word.lower()
    if word.isdigit():
        return "number"
    if not _ROMAN.fullmatch(word):
        return "letter"
    if len(word) > 1:               # 'ii', 'iv': never a letter
        return "roman"
    if deeper:
        return "roman"
    return "letter" if previous is not None and word == _next_letter(previous) else "roman"

def _margin(page_lines: list[Line]) -> float:
    """Where the left margin is. Question numbers and first-level labels sit on it, and
    everything else is indented from it, so the smallest x0 among the short bold lines is
    the margin even on a paper with unusual spacing."""
    candidates = [l.x0 for l in page_lines
                  if l.bold and len(l.text) <= 6 and (_NUMBER.match(l.text) or _LABEL.match(l.text))]
    return min(candidates) if candidates else min((l.x0 for l in page_lines), default=0.0)

def _events(doc: Document, expect: list[int]) -> list[tuple[Event, Line, str]]:
    """Walk the cleaned lines once and say what each one is."""
    margin = _margin([l for p in doc.pages for l in p.lines])
    out: list[tuple[Event, Line, str]] = []
    for page in doc.pages:
        for line in page.lines:
            text = line.text
            if line.role is Role.MARK_TAG:
                out.append((Event.MARK, line, text.strip("[]")))
                continue
            if line.role is Role.TOTAL:
                out.append((Event.TOTAL, line, text))
                continue
            if line.role is Role.ANSWER_SPACE:
                continue
            if line.role in (Role.FIGURE_LABEL, Role.CAPTION):
                out.append((Event.FIGURE, line, text))
                continue
            if not text:
                continue

            if (m := _NUMBER.match(text)) and line.bold and line.x0 <= margin + _MARGIN_SLACK:
                # A bold number on its own at the margin is only the next question when it
                # is the next number. '24' in the middle of a sentence is never bold and
                # never at the margin, but a figure's axis value can be both.
                if int(m[1]) == expect[0]:
                    expect[0] += 1
                    out.append((Event.QUESTION, line, m[1]))
                    continue
            if (m := _LABEL.match(text)):
                out.append((Event.LABEL, line, m[1].lower()))
                continue
            if (m := _REF.search(text)) and len(text) <= 40:
                out.append((Event.REF, line, m[0]))
                continue
            # A mark tag can close a part from the end of its own line, with no answer
            # space under it -- common inside a table and after 'Explain your answer. [2]'.
            if (m := _MARK_END.search(text)):
                head = text[:m.start()].strip()
                if head:
                    out.append((Event.TEXT, line, head))
                out.append((Event.MARK, line, m[1]))
                continue
            out.append((Event.TEXT, line, text))
    return out

class _Builder:
    """Holds the one question being built. Everything that needs the stack lives here."""

    def __init__(self, report: SegmentReport) -> None:
        self.report = report
        self.questions: list[Question] = []
        self.number: int | None = None
        self.stem: list[str] = []
        self.parts: list[Part] = []
        self.stack: list[_Node] = []
        self.last_at_level: dict[int, str] = {}
        self.start_page = 0
        self.end_page = 0
        self.ref: str | None = None
        self.declared_total: int | None = None
        self.figures: list[tuple[str, int]] = []

    # ------------------------------------------------------------------ labels
    def _push(self, word: str, line: Line) -> None:
        while self.stack and line.x0 < self.stack[-1].x0 + _INDENT:
            self._abandon(self.stack.pop())
        depth = len(self.stack)
        kind = label_kind(word, self.last_at_level.get(depth), deeper=depth > 0)
        if kind == "roman" and depth == 0:
            # A roman numeral at the top level means the (a) above it was never closed.
            self.report.warnings.append(
                f"Q{self.number}: '({word})' is at the left margin but reads as a numeral; "
                "the part it belongs to could not be identified")
        self.last_at_level[depth] = word
        for deeper in [d for d in self.last_at_level if d > depth]:
            del self.last_at_level[deeper]
        self.stack.append(_Node(label=word, x0=line.x0, page=line.page))

    def _abandon(self, node: _Node) -> None:
        """A label closed without a mark tag. Its text is context for what follows, which
        is the normal case for a group like '(b)', so this is not a warning on its own."""
        if self.stack:
            self.stack[-1].lines.extend(node.lines)
        elif node.lines:
            self.stem.extend(node.lines)

    # ------------------------------------------------------------------- parts
    def text(self, words: str) -> None:
        (self.stack[-1].lines if self.stack else self.stem).append(words)

    def mark(self, marks: int, line: Line) -> None:
        if self.number is None:
            return
        node = self.stack.pop() if self.stack else None
        path = [n.label for n in self.stack] + ([node.label] if node else [])
        chain = [" ".join(self.stem).strip()] + [n.text for n in self.stack if n.text]
        part = Part(
            id=make_part_id(self.number, path),
            label_path=path,
            text=node.text if node else " ".join(self.stem).strip(),
            marks=marks,
            command_word=None,
            stem_chain=[c for c in chain if c],
            start_page=node.page if node else self.start_page,
            end_page=line.page,
        )
        part.command_word = detect_command_word(part.text) or detect_command_word(
            " ".join(part.stem_chain))
        if not part.text:
            self.report.warnings.append(f"{part.id}: worth {marks} mark(s) but no question text "
                                        "was found for it")
        self.parts.append(part)
        self.end_page = max(self.end_page, line.page)
        if node is None:
            # The question itself was the answerable part; nothing is left to carry text.
            self.stem = []

    # --------------------------------------------------------------- questions
    def open(self, number: int, line: Line) -> None:
        self.close()
        self.number = number
        self.start_page = self.end_page = line.page

    def close(self) -> None:
        if self.number is None:
            return
        while self.stack:
            self._abandon(self.stack.pop())
        if not self.parts:
            self.report.warnings.append(
                f"Q{self.number}: no mark tag anywhere in it, so it has no answerable part "
                "and was not indexed")
        else:
            question = Question(
                number=self.number,
                stem=" ".join(self.stem).strip(),
                parts=self.parts,
                start_page=self.start_page,
                end_page=max(self.end_page, self.start_page),
                ref=self.ref,
            )
            if self.declared_total is not None and question.total_marks != self.declared_total:
                self.report.warnings.append(
                    f"Q{self.number}: the parts add up to {question.total_marks} but the paper "
                    f"says [Total: {self.declared_total}]")
            self.questions.append(question)
        self.number = None
        self.stem, self.parts, self.stack = [], [], []
        self.last_at_level = {}
        self.ref = None
        self.declared_total = None
        self.figures = []

def segment_questions(doc: Document) -> tuple[list[Question], SegmentReport]:
    """Cleaned lines -> the Question/Part tree of one written paper."""
    report = SegmentReport()
    builder = _Builder(report)
    captions: dict[int, list[tuple[str, int]]] = {}

    for event, line, value in _events(doc, expect=[1]):
        if event is Event.QUESTION:
            builder.open(int(value), line)
        elif builder.number is None:
            # Front matter: the cover page and the instructions, before question 1.
            continue
        elif event is Event.LABEL:
            builder._push(value, line)
        elif event is Event.TEXT:
            builder.text(value)
        elif event is Event.MARK:
            builder.mark(int(value), line)
        elif event is Event.TOTAL:
            builder.declared_total = int(re.sub(r"\D", "", value) or 0)
            builder.close()
        elif event is Event.REF:
            builder.ref = value
        elif event is Event.FIGURE:
            if line.role is Role.CAPTION:
                captions.setdefault(builder.number, []).append((line.text, line.page))
    builder.close()

    for question in builder.questions:
        for label, page in captions.get(question.number, []):
            question.figures.append(_figure_ref(label, page))
    report.questions = len(builder.questions)
    report.parts = sum(len(q.parts) for q in builder.questions)
    return builder.questions, report

def _figure_ref(label: str, page: int):
    from ..models import FigureRef
    return FigureRef(label=label.strip(), page=page)

# A data table's cells are mostly filled. A chart's gridlines produce a table shape with
# almost nothing in it.
_TABLE_FILL = 0.5

def _is_data_table(rows: list[list[str]]) -> bool:
    """Tell a table a student reads from the ruled grid behind a graph.

    The table finder follows drawn lines, and the gridlines of an oxygen dissociation
    curve are drawn lines in a rectangle. What comes out is a table whose cells are
    almost all empty, with the curve labels A, B and C scattered through it -- and if
    that reaches the chunk, the model is handed a page of pipes and told it is data.

    How full the cells are is what separates them, and it separates them cleanly: across
    the fixtures every real table came out at least 87% full and every figure's grid at
    most 16%. Position does not help here, because a ruled table is itself drawn with
    lines, so testing whether it overlaps a drawing rejects the real ones too.
    """
    if len(rows) < 2 or max((len(r) for r in rows), default=0) < 2:
        return False
    cells = [cell for row in rows for cell in row]
    return bool(cells) and sum(1 for c in cells if c.strip()) / len(cells) >= _TABLE_FILL

def attach_tables(questions: list[Question], pages: list[Page]) -> None:
    """Give each question the ruled tables printed inside it. A data table is part of the
    question a student reads, so the model has to see it."""
    by_page = {p.number: p for p in pages}
    for question in questions:
        for page_no in range(question.start_page, question.end_page + 1):
            page = by_page.get(page_no)
            if page is None:
                continue
            for table in page.tables:
                rows = _table_rows(page, table)
                if _is_data_table(rows):
                    question.tables.append(rows)

def _table_rows(page: Page, table) -> list[list[str]]:
    """Rebuild a table's rows from the lines that fell inside it, so the cells carry the
    same cleaning as the rest of the page."""
    rows: dict[int, dict[int, list[str]]] = {}
    for line in page.lines:
        if line.table != table.index or not line.text:
            continue
        rows.setdefault(round(line.y0 / 4), {}).setdefault(table.column_of(line.x0), []).append(line.text)
    out = []
    for _, cells in sorted(rows.items()):
        width = max(cells) + 1 if cells else 0
        out.append([" ".join(cells.get(i, [])) for i in range(width)])
    return out
