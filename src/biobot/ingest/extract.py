"""PDF -> positioned lines. The first stage that opens a file.

Not a text dump. Every later stage needs the layout: segment_qp decides a question
has started because a bold number sits at the left margin, clean decides a line is a
running header because the same text sits at the same height on most pages, and the
mark-scheme parsers need to know which ruled table a line fell in. Throw the geometry
away here and none of that is recoverable.

Two things are easy to get wrong:

Rotation. A Cambridge mark scheme is a landscape page stored as a portrait page with a
/Rotate 90 entry. PyMuPDF reports text in *unrotated* coordinates while page.rect is the
rotated one, so read raw, every line comes out vertical and every position is garbage.
Each bbox is put through page.rotation_matrix here, once, so everything downstream sees
the page the way a reader sees it.

Page identity. Pages are numbered as the PDF numbers them and no page is ever dropped,
even when it holds nothing but a drawing. A citation has to lead a student back to the
right page of the real paper.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import fitz

# A span's font name ends in -Bold / ,Bold / Black for a bold face in every PDF producer
# Cambridge and our generator use.
_BOLD_NAMES = ("bold", "black", "heavy", "semibold")

Bbox = tuple[float, float, float, float]

class ExtractError(RuntimeError):
    """The file could not be opened or read as a PDF. The pipeline reports it and moves on."""

class Role(str, Enum):
    """What a line turned out to be. extract() calls everything TEXT; clean() decides.
    Only TEXT and the two label roles carry words a student should read, but every role
    keeps its geometry, so a part that runs onto the next page still knows it did."""
    TEXT = "text"
    ANSWER_SPACE = "answer_space"   # dotted answer lines, "answer = ...... unit"
    MARK_TAG = "mark_tag"           # "[3]" rescued off the end of an answer line
    TOTAL = "total"                 # "[Total: 7]"
    FIGURE_LABEL = "figure_label"   # a word printed inside a drawing
    CAPTION = "caption"             # "Fig. 2.1" standing on its own line

@dataclass(frozen=True)
class Line:
    """One line of text with everything the later stages reason about."""
    text: str
    page: int                       # 1-based, as the PDF numbers it
    bbox: Bbox                      # displayed coordinates: rotation already applied
    size: float                     # the dominant font size on the line
    bold: bool                      # the line *starts* bold: that is what marks a label
    upright: bool                   # reads left to right after rotation
    table: int | None = None        # index into Page.tables, or None outside every table
    role: Role = Role.TEXT

    @property
    def x0(self) -> float: return self.bbox[0]
    @property
    def y0(self) -> float: return self.bbox[1]
    @property
    def x1(self) -> float: return self.bbox[2]
    @property
    def y1(self) -> float: return self.bbox[3]
    @property
    def width(self) -> float: return self.bbox[2] - self.bbox[0]

    def shifted(self, **kw) -> Line:
        """A copy with some fields replaced. clean.py rewrites text and keeps the geometry."""
        return Line(**{**self.__dict__, **kw})

@dataclass(frozen=True)
class Table:
    """A ruled table found on the page. The cells are not read here: ms/base.py assigns
    lines to columns itself, because a merged cell has to go to the nearest column and
    extract() has no idea which layout it is looking at."""
    index: int
    bbox: Bbox
    col_x: tuple[float, ...]        # left edge of each column, left to right
    header: tuple[str, ...]         # first row, stripped; () when the table has no text row

    def column_of(self, x: float) -> int:
        """The column a line starting at x belongs to: the last one that starts at or before it."""
        col = 0
        for i, left in enumerate(self.col_x):
            if x >= left - 2.0:        # 2pt of slack: cell padding varies by a hair
                col = i
        return col

@dataclass
class Page:
    number: int                     # 1-based
    width: float
    height: float
    rotation: int                   # what the PDF asked for, before we undid it
    lines: list[Line] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    images: int = 0                 # embedded rasters. Counted, never read: there is no OCR
    image_boxes: list[Bbox] = field(default_factory=list)
    drawings: list[Bbox] = field(default_factory=list)   # vector art: where a figure sits

    @property
    def text(self) -> str:
        return "\n".join(l.text for l in self.lines)

    def reading(self) -> list[Line]:
        """The lines that carry words, in reading order. Answer space and mark tags are
        structure, not prose, so they are left out."""
        return [l for l in self.lines if l.role in (Role.TEXT, Role.FIGURE_LABEL, Role.CAPTION)]

    def figure_regions(self, gap: float = 12.0) -> list[Bbox]:
        """Where the pictures are. A drawing is reported one path at a time -- a trolley is
        ten rectangles and lines -- so the paths are merged into the regions a reader would
        point at, and single strokes (a rule under a heading) are left out.

        clean.py uses these to tell a label printed on a diagram from a short line of
        chemistry, and figures.py crops them."""
        boxes = [b for b in self.drawings if b[2] - b[0] >= 2 or b[3] - b[1] >= 2]
        boxes += [b for b in self.image_boxes]
        merged: list[list[float]] = []
        for box in sorted(boxes, key=lambda b: (b[1], b[0])):
            x0, y0, x1, y1 = box
            for m in merged:
                if x0 - gap <= m[2] and m[0] - gap <= x1 and y0 - gap <= m[3] and m[1] - gap <= y1:
                    m[0], m[1] = min(m[0], x0), min(m[1], y0)
                    m[2], m[3] = max(m[2], x1), max(m[3], y1)
                    break
            else:
                merged.append([x0, y0, x1, y1])
        # Merging is one pass, so two clusters that grew towards each other are joined here.
        changed = True
        while changed:
            changed = False
            for i, a in enumerate(merged):
                for b in merged[i + 1:]:
                    if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                        b[0], b[1] = min(a[0], b[0]), min(a[1], b[1])
                        b[2], b[3] = max(a[2], b[2]), max(a[3], b[3])
                        merged.remove(a)
                        changed = True
                        break
                if changed:
                    break
        return [tuple(m) for m in merged if m[2] - m[0] >= 40 and m[3] - m[1] >= 25]

    @property
    def image_only(self) -> bool:
        """Nothing readable on the page, but something is printed on it. clean.py flags these
        so a gap in the text is visibly a picture and not a parser failure."""
        return not self.lines and bool(self.images or self.drawings)

@dataclass
class Document:
    source: str                     # file name, for messages and for Paper.source
    path: Path
    page_count: int
    pages: list[Page] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def lines(self) -> list[Line]:
        return [l for p in self.pages for l in p.lines]

def _is_bold(font: str) -> bool:
    low = font.lower()
    return any(name in low for name in _BOLD_NAMES)

def _apply(matrix: fitz.Matrix, bbox) -> Bbox:
    """A bbox through the rotation matrix. Rotating can swap which corner is which,
    so the result is normalised back to (left, top, right, bottom)."""
    r = fitz.Rect(bbox) * matrix
    r.normalize()
    return (r.x0, r.y0, r.x1, r.y1)

def _upright(direction, matrix: fitz.Matrix) -> bool:
    """Is the line horizontal once the page rotation is undone? A rotated margin note on a
    Cambridge paper ('Do not write in this margin') stays non-upright and clean.py drops it."""
    dx, dy = direction
    x = dx * matrix.a + dy * matrix.c
    y = dx * matrix.b + dy * matrix.d
    return abs(x) >= abs(y)

def _line(raw: dict, page_no: int, matrix: fitz.Matrix) -> Line | None:
    spans = [s for s in raw["spans"] if s["text"].strip()]
    if not spans:
        return None
    text = "".join(s["text"] for s in raw["spans"])
    if not text.strip():
        return None
    # The dominant size is the one most of the characters are set in: a trailing footnote
    # marker must not decide that a heading is body text.
    size = max(spans, key=lambda s: len(s["text"]))["size"]
    return Line(text=text.rstrip(),
                page=page_no,
                bbox=_apply(matrix, raw["bbox"]),
                size=round(size, 2),
                bold=_is_bold(spans[0]["font"]),
                upright=_upright(raw["dir"], matrix))

def _tables(page: fitz.Page, matrix: fitz.Matrix) -> list[Table]:
    """Ruled tables only. The default finder follows drawn lines, which is what we want:
    a prose page with aligned words must not become a table."""
    out: list[Table] = []
    try:
        found = page.find_tables()
    except Exception:                      # a malformed drawing tree: no tables, not a failure
        return out
    for i, t in enumerate(found.tables):
        rows = t.extract()
        header = tuple((c or "").strip().replace("\n", " ") for c in rows[0]) if rows else ()
        # t.header.cells is None on a table the finder could not give a header to; the cell
        # boxes of the first row are the reliable column edges either way.
        cells = [c for c in (t.rows[0].cells if t.rows else []) if c]
        col_x = tuple(_apply(matrix, c)[0] for c in cells)
        out.append(Table(index=i, bbox=_apply(matrix, t.bbox), col_x=col_x, header=header))
    return out

def _with_table(line: Line, tables: list[Table]) -> Line:
    """Which table the line fell in. Tables do not nest, so the first hit is the answer."""
    for t in tables:
        x0, y0, x1, y1 = t.bbox
        if x0 - 2 <= line.x0 and line.x1 <= x1 + 2 and y0 - 2 <= line.y0 and line.y1 <= y1 + 2:
            return line.shifted(table=t.index)
    return line

def extract_page(page: fitz.Page, number: int) -> Page:
    matrix = page.rotation_matrix
    rect = page.rect
    out = Page(number=number, width=rect.width, height=rect.height, rotation=page.rotation)
    out.tables = _tables(page, matrix)
    try:
        blocks = page.get_text("dict")["blocks"]
    except Exception as e:
        raise ExtractError(f"page {number}: {e}") from e
    lines: list[Line] = []
    for block in blocks:
        if block["type"] == 1:                     # an embedded image
            out.images += 1
            out.image_boxes.append(_apply(matrix, block["bbox"]))
            continue
        for raw in block["lines"]:
            line = _line(raw, number, matrix)
            if line is not None:
                lines.append(_with_table(line, out.tables))
    # Blocks come out in the producer's order, which puts the footer first on these papers.
    # Everything downstream reads the page as a reader does: top to bottom, left to right.
    out.lines = sorted(lines, key=lambda l: (round(l.y0, 1), l.x0))
    try:
        out.drawings = [_apply(matrix, d["rect"]) for d in page.get_drawings()]
    except Exception:
        out.drawings = []
    return out

def extract(path: Path) -> Document:
    """Read one PDF. Raises ExtractError; the caller keeps the file's old chunks and goes on."""
    try:
        doc = fitz.open(path)
    except Exception as e:
        raise ExtractError(f"{path.name}: cannot be opened as a PDF ({e})") from e
    with doc:
        if doc.is_encrypted and not doc.authenticate(""):
            raise ExtractError(f"{path.name}: the PDF is password protected")
        out = Document(source=path.name, path=path, page_count=doc.page_count)
        for i, page in enumerate(doc, start=1):
            try:
                out.pages.append(extract_page(page, i))
            except ExtractError as e:
                # One unreadable page does not cost us the other nineteen; the slot is kept
                # so the page numbers after it still match the PDF.
                out.warnings.append(f"{path.name}: {e}")
                out.pages.append(Page(number=i, width=page.rect.width, height=page.rect.height,
                                      rotation=page.rotation))
    if not any(p.lines for p in out.pages):
        out.warnings.append(f"{path.name}: no text anywhere in {out.page_count} pages. "
                            "A scanned PDF cannot be used: there is no OCR in this version")
    return out
