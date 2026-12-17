"""The shared table finder. Every mark scheme is a table; only the notation differs.

What this does and nothing more: find the answer table by its header, ignore the
abbreviations table, put each line in the right column even when the cell is merged,
rejoin a point that wrapped across two lines, and join a row that was split by a page
break. The rows come out verbatim.

What this deliberately does not do: read a ';', a tick or a C1. A parser that knew about
all three notations at once would have to guess which one it was looking at on every
line, and the subject parsers exist precisely so that it never has to.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..extract import Document, Line, Page, Table

# A part id as the Question column writes it: 1, 1(a), 1(b)(ii).
_ROW_ID = re.compile(r"^\s*(\d{1,2})\s*((?:\(\s*[a-z]{1,4}\s*\))*)\s*$", re.IGNORECASE)
_HEADER_QUESTION = ("question", "qn", "q")
_HEADER_ANSWER = ("answer", "key", "answers", "expected answer")
_ABBREVIATION = ("abbreviation", "abbreviations", "symbol", "mark scheme abbreviations")
# A line the typesetter broke runs out to the edge of its column. "Close enough to the
# edge" has to be read as a fraction of the column, because the answer column of a
# chemistry scheme is a third narrower than a biology one. Calibrated on the fixtures.
_FULL_WIDTH = 0.09

@dataclass(frozen=True)
class CellLine:
    """One printed line inside a cell, and whether the typesetter had to break it.

    `full` is the only thing about a wrapped line that can be known without reading the
    notation: it ran out to the edge of its column. Whether that means the point carries
    on is the subject parser's call -- biology ends a point with ';' however short the
    line is, and physics has no terminator at all and nothing but the geometry to go on.
    """
    text: str
    gap: float              # how far short of its column's right edge the line stopped,
                            # as a fraction of the column width
    y: float = 0.0          # where the line sits, for layouts that read their own column

    @property
    def full(self) -> bool:
        """The line ran out to the edge of its column, so the typesetter broke it."""
        return self.gap <= _FULL_WIDTH

@dataclass
class RawRow:
    """One row of the answer table, exactly as it was printed."""
    id: str
    answer: list[CellLine] = field(default_factory=list)
    marks: list[CellLine] = field(default_factory=list)      # the Marks cell, line by line
    guidance: list[CellLine] = field(default_factory=list)
    page: int = 0

    def marks_text(self) -> str:
        return " ".join(c.text for c in self.marks)

def rejoin(lines: list[CellLine], ends_point, starts_own=lambda text: False) -> list[str]:
    """Put back together the points a typesetter broke across two printed lines.

    The caller supplies the notation, because only the caller knows it.

    `ends_point` says whether a line has finished a creditable point. Where the notation
    marks that outright -- a ';' in biology, a tick in chemistry -- it is the whole
    answer, and a line without one carries on however short it is. Where the notation
    marks nothing, as in physics and in every Guidance column, pass `by_width`: then the
    column edge is all there is to go on, and a line that stopped short has finished.

    `starts_own` names the lines that begin something of their own however the line above
    them ended -- a ruling, or a cap like 'any two from:'. Without it, 'sign and units
    required' swallows the 'allow ecf from the energy value' printed under it.
    """
    out: list[str] = []
    open_point = False
    for cell in lines:
        own = starts_own(cell.text)
        if open_point and out and not own:
            out[-1] = f"{out[-1]} {cell.text}".strip()
        else:
            out.append(cell.text)
        # `own` decides only whether this line joins the one above it. Whether the line
        # just placed is finished is still the notation's call: 'do not allow a fragment'
        # begins a ruling of its own and is also only half of it, with 'that has gained
        # two H atoms' printed underneath.
        open_point = not ends_point(cell.text, cell.full)
    return [line for line in out if line]

def by_width(text: str, full: bool) -> bool:
    """`ends_point` for a layout that has no terminator: the column edge decides."""
    return not full

def never(text: str, full: bool) -> bool:
    """`ends_point` for a Guidance column. Guidance is set ragged-right, so how far a line
    reached says nothing, and one piece of guidance runs on until the next one announces
    itself with 'allow' or 'do not allow'. `starts_own` is the whole of the rule there."""
    return False

@dataclass
class MsRows:
    rows: list[RawRow] = field(default_factory=list)
    header: tuple[str, ...] = ()
    warnings: list[str] = field(default_factory=list)

    @property
    def has_guidance(self) -> bool:
        return any("guidance" in h.lower() for h in self.header)

def normalise_id(text: str) -> str | None:
    """'1 (b) (ii)' -> '1(b)(ii)'. None when it is not a part id at all."""
    m = _ROW_ID.match(text)
    if not m:
        return None
    labels = re.findall(r"\(\s*([a-z]{1,4})\s*\)", m[2], re.IGNORECASE)
    return m[1] + "".join(f"({l.lower()})" for l in labels)

def _is_answer_table(table: Table) -> bool:
    header = [h.lower().strip() for h in table.header]
    if not header or len(header) < 2:
        return False
    if any(header[0].startswith(a) for a in _ABBREVIATION):
        return False
    return (any(header[0].startswith(q) for q in _HEADER_QUESTION)
            and any(header[1].startswith(a) for a in _HEADER_ANSWER))

def _continues(table: Table) -> bool:
    """A table on a later page that carries on the previous one: a Cambridge scheme
    repeats the header, but a scheme that does not still has to be read."""
    header = [h.lower().strip() for h in table.header]
    if len(header) < 2 or any(header[0].startswith(a) for a in _ABBREVIATION):
        return False
    return normalise_id(table.header[0]) is not None

def _column_edges(table: Table) -> list[float]:
    """Where each column runs out of room: the next column's left edge, and the table's
    own right edge for the last one. This is what a wrapped line runs up against, and it
    is a property of the layout rather than of the text, so an answer that happens to be
    short everywhere in one row cannot move it."""
    edges = []
    for i in range(len(table.col_x)):
        edges.append(table.col_x[i + 1] if i + 1 < len(table.col_x) else table.bbox[2])
    return edges or [table.bbox[2]]

def _page_rows(page: Page, table: Table, header_seen: bool) -> list[RawRow]:
    lines = [l for l in page.lines if l.table == table.index and l.text]
    if not lines:
        return []
    edges = _column_edges(table)
    header_texts = {h.lower().strip() for h in table.header if h.strip()}

    rows: list[RawRow] = []
    cells: dict[int, list[tuple[str, float]]] = {}
    started = False

    def flush() -> None:
        if not rows:
            return
        row = rows[-1]
        for col, items in sorted(cells.items()):
            if col == 0:
                continue
            target = row.answer if col == 1 else row.marks if col == 2 else row.guidance
            target.extend(items)
        cells.clear()

    for line in lines:
        col = table.column_of(line.x0)
        text = line.text.strip()
        if not started and header_seen and text.lower() in header_texts and col < 4:
            continue                                  # the repeated header row
        if col == 0 and (part := normalise_id(text)):
            flush()
            rows.append(RawRow(id=part, page=page.number))
            started = True
            continue
        if not rows:
            # Text in the answer column before any id: the tail of a row that began on the
            # page before. The caller stitches it on.
            rows.append(RawRow(id="", page=page.number))
        left = table.col_x[col] if col < len(table.col_x) else table.bbox[0]
        edge = edges[col] if col < len(edges) else table.bbox[2]
        width = max(edge - left, 1.0)
        cells.setdefault(col, []).append(
            CellLine(text, (edge - line.x1) / width, line.y0))
    flush()
    return rows

def find_rows(doc: Document) -> MsRows:
    """Every row of the answer table, in order, across every page."""
    out = MsRows()
    header_seen = False
    for page in doc.pages:
        for table in page.tables:
            if _is_answer_table(table):
                if not out.header:
                    out.header = table.header
                header_seen = True
            elif not (header_seen and _continues(table)):
                continue
            for row in _page_rows(page, table, header_seen):
                if row.id:
                    out.rows.append(row)
                elif out.rows:
                    # A row split by a page break. Its id is on the page before.
                    out.rows[-1].answer.extend(row.answer)
                    out.rows[-1].marks.extend(row.marks)
                    out.rows[-1].guidance.extend(row.guidance)
                elif any((row.answer, row.marks, row.guidance)):
                    out.warnings.append(
                        f"{doc.source}: text on page {page.number} is in the answer table "
                        "but no question number was found for it, so it was skipped")
    if not out.rows:
        out.warnings.append(
            f"{doc.source}: no Question / Answer table was found. The mark scheme could "
            "not be read, so the questions keep their text but carry no mark points")
    return out
