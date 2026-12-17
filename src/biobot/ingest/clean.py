"""Strip what is printing, keep what is content.

Every line that survives keeps its page and its position, and a page is emptied, never
dropped. A citation has to send the student to the right page of the real PDF, and a
part that runs onto the next page has to know that it did.

Two rules are here because the first version got them wrong, and the full-paper fixtures
record exactly what it cost:

A running header is found by position, not by wording -- the same shape of text at the
same height on most of the pages. The catch is that the last answer line of a part
('..... [3]') lands at the top of a page often enough to look like one. Three of the
seventeen questions in 9700_s98_22 disappeared that way, because losing the mark tag
loses the part. Answer dots and mark tags are therefore never candidates for the test.

A short line is only a figure label when it is printed inside a drawing. 'NaOH(aq).' is
a short line in the middle of a chemistry question and it is the answer to the question;
'0.6 kg' is a short line sitting on top of a trolley. Position tells them apart and
wording does not.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from .extract import Document, Line, Page, Role

# A run of dots or underscores long enough to be an answer space, never punctuation.
_DOTS = re.compile(r"[.․…_·]{4,}")
_DOT_CHARS = set(".․…_· \t")
# U+2070 to U+209F is the whole superscript-and-subscript block; the other three are the
# Latin-1 strays that a squared or cubed unit is usually written with.
_KEEP_FOLD = frozenset(map(chr, (*range(0x2070, 0x20A0),      # superscripts, subscripts
                                  *range(0x2150, 0x2160),      # vulgar fractions
                                  0xB2, 0xB3, 0xB9, 0xBC, 0xBD, 0xBE)))
# "[3]" or "(3 marks)" at the end of a line: the thing that makes a part answerable.
_MARK_TAG = re.compile(r"[\[(]\s*(\d{1,2})\s*(?:marks?)?\s*[\])]\s*$", re.IGNORECASE)
_TOTAL = re.compile(r"^[\[(]?\s*total\s*[:=]?\s*(\d{1,3})\s*(?:marks?)?\s*[\])]?\s*$", re.IGNORECASE)
_ANSWER_EQ = re.compile(r"^\s*answer\s*[=:]", re.IGNORECASE)
_CAPTION = re.compile(r"^\s*(?:fig\.?|figure|table|chart|graph)\s*\.?\s*\d+(?:\.\d+)*\s*$", re.IGNORECASE)
_PAGE_NUMBER = re.compile(r"^\s*(?:page\s*)?\d{1,3}\s*$", re.IGNORECASE)
# A bold number or (a) alone at the left margin: the paper's own structure, never printing.
_STRUCTURAL = re.compile(r"^\(?\s*(?:\d{1,2}\.?|[a-z]{1,5})\s*\)?$", re.IGNORECASE)
_DIGITS = re.compile(r"\d+")

# Lines that are always printing, whatever page they are on.
_BOILERPLATE = (
    re.compile(r"\[?\s*turn\s+over", re.IGNORECASE),
    re.compile(r"©|\(c\)\s*ucles|ucles\s*20\d\d", re.IGNORECASE),
    re.compile(r"^\s*blank\s+page\s*$", re.IGNORECASE),
    re.compile(r"permission\s+to\s+reproduce", re.IGNORECASE),
    re.compile(r"cambridge\s+assessment\s+international\s+education", re.IGNORECASE),
    re.compile(r"do\s+not\s+write\s+in\s+(?:this|the)\s+(?:margin|barcode)", re.IGNORECASE),
    re.compile(r"^\s*\*?\d{10,}\*?\s*$"),                       # the scanning barcode
    re.compile(r"www\.|https?://", re.IGNORECASE),
)

# A header or footer lives in the top or bottom twelfth of the page...
_EDGE = 0.12
# ...and repeats on at least this share of the pages.
_EDGE_SHARE = 0.4
# How close to the left margin a line must start to count as the paper's structure.
_MARGIN_SLACK = 6.0
# A figure label is short. Longer than this and it is prose, wherever it sits.
_LABEL_CHARS = 32
# How far off the edge of a drawing a label may sit and still belong to it. An axis title
# sits about 27pt below its axis, which sets the floor.
_LABEL_REACH = 30.0
# ...and a label is a label, not a sentence someone parked next to a picture.
_LABEL_WORDS = 8

@dataclass
class CleanReport:
    pages_emptied: list[int] = field(default_factory=list)
    image_only_pages: list[int] = field(default_factory=list)
    dropped: Counter = field(default_factory=Counter)      # reason -> how many lines
    warnings: list[str] = field(default_factory=list)

def normalise(text: str) -> str:
    """Undo the extractor's artefacts without touching the science.

    NFKC folds the ligatures and the full-width punctuation a PDF producer leaves behind.
    It would also flatten every superscript and subscript: the base units of the joule
    would come out 'kg m2 s-2' and the manganese(II) ion 'Mn2+'. A charge written above
    the line is not the same thing as a charge written on it, and the mark scheme wants
    the one the paper printed, so those forms are held back from the fold.
    """
    out = []
    for ch in text:
        out.append(ch if ch in _KEEP_FOLD else unicodedata.normalize("NFKC", ch))
    text = "".join(out)
    text = text.replace(" ", " ").replace("​", "")
    return re.sub(r"[ \t]+", " ", text).strip()

def _in_drawing(line: Line, regions: list[tuple[float, float, float, float]]) -> bool:
    """Is the line printed on a figure? A label often hangs just off the edge of the art
    it names ('pivot' under the pivot, 'F' past the end of the arrow), so the regions are
    given a little room rather than being treated as hard borders."""
    for x0, y0, x1, y1 in regions:
        dx = max(x0 - line.x1, line.x0 - x1, 0.0)      # 0 when the two overlap in x
        dy = max(y0 - line.y1, line.y0 - y1, 0.0)
        # The left edge matters on its own. A wrapped line of the question stem runs under
        # the figure and so overlaps it in x, but it starts back at the body margin, where
        # nothing printed on a diagram ever starts.
        if dx <= _LABEL_REACH and dy <= _LABEL_REACH and line.x0 >= x0 - _LABEL_REACH:
            return True
    return False

def _mostly_dots(text: str) -> bool:
    if not _DOTS.search(text):
        return False
    body = text.strip()
    dots = sum(1 for c in body if c in _DOT_CHARS)
    return dots >= max(8, len(body) * 0.5)

def _edge_band(line: Line, page: Page) -> bool:
    top = page.height * _EDGE
    return line.y1 <= top or line.y0 >= page.height - top

def _shape(text: str) -> str:
    """Page numbers differ page to page; the shape they share does not. '9700/22/M/J/98'
    and 'Page 4 of 12' both collapse to a constant."""
    return _DIGITS.sub("#", text.strip().lower())

def _margin(doc: Document) -> float:
    """Where the paper's structure starts. Question numbers and first-level labels are
    bold and sit on this line; a header or a page number never does."""
    xs = [l.x0 for p in doc.pages for l in p.lines
          if l.bold and len(l.text.strip()) <= 6 and _STRUCTURAL.match(l.text.strip())]
    return min(xs) if xs else -1.0

def _structural(line: Line, margin: float) -> bool:
    """A bold number or label at the left margin. Never printing, wherever it sits on the
    page -- question 1 starts at the top of page 2 and every MCQ page starts the same way,
    so without this it reads as both a page number and a running header, and the question
    disappears. Three of the seventeen questions in 9700_s98_22 were lost exactly here."""
    return (margin >= 0 and line.bold and line.x0 <= margin + _MARGIN_SLACK
            and _STRUCTURAL.match(line.text.strip()) is not None)

def _body_columns(doc: Document) -> set[int]:
    """The x positions the paper sets its content at.

    A paper is typeset in a few columns -- the question number, the labels, the text -- and
    every line of content starts on one of them. What is printed around the content does
    not: a page number is centred, a header sits outside the text block, 'Turn over' is
    pushed to the right edge. So a line that starts on a body column is content, however
    much it looks like a page number from its wording and its height.

    Without this, the last option of the last question on a page ('D   6', sitting in the
    bottom twelfth) is read as a page number, and the question loses an option.
    """
    counts = Counter(round(l.x0) for p in doc.pages for l in p.lines if not _edge_band(l, p))
    return {x for x, n in counts.items() if n >= 3}

def _on_body_column(line: Line, columns: set[int]) -> bool:
    return any(round(line.x0) + d in columns for d in (-1, 0, 1))

def _running(doc: Document, margin: float, columns: set[int]) -> set[tuple[str, int]]:
    """(shape, rounded y) pairs that repeat near the same edge on enough pages to be
    printing rather than content. Answer dots, mark tags and the paper's own structure
    never qualify: each of them repeats at the same height exactly like a header."""
    pages = max(1, sum(1 for p in doc.pages if p.lines))
    seen: dict[tuple[str, int], set[int]] = {}
    for page in doc.pages:
        for line in page.lines:
            if (not _edge_band(line, page) or _mostly_dots(line.text)
                    or _MARK_TAG.search(line.text) or _structural(line, margin)
                    or _on_body_column(line, columns)):
                continue
            key = (_shape(line.text), round(line.y0 / 4))
            seen.setdefault(key, set()).add(page.number)
    need = max(2, round(pages * _EDGE_SHARE))
    return {key for key, on in seen.items() if len(on) >= need}

def _classify(line: Line, page: Page, running: set[tuple[str, int]], margin: float,
              columns: set[int], regions: list[tuple[float, float, float, float]],
              report: CleanReport) -> Line | None:
    """One line: the same line with a role, or None when it is printing."""
    text = normalise(line.text)
    if not text:
        return None

    if not line.upright:
        report.dropped["rotated margin text"] += 1
        return None
    for pattern in _BOILERPLATE:
        if pattern.search(text):
            report.dropped["boilerplate"] += 1
            return None

    # The two rules that work by position can only fire on a line that is not where the
    # paper sets its content. They are the rules that cost v2 whole questions, and this is
    # what holds them back: a question number, an answer line and the last option on a page
    # all look like printing from their wording and their height, and all three sit on a
    # body column, where nothing printed around the text ever does.
    if not (_structural(line, margin) or _on_body_column(line, columns)):
        if (_shape(text), round(line.y0 / 4)) in running:
            report.dropped["running header or footer"] += 1
            return None
        if _edge_band(line, page) and _PAGE_NUMBER.match(text):
            report.dropped["page number"] += 1
            return None

    if (m := _TOTAL.match(text)):
        return line.shifted(text=f"[Total: {m[1]}]", role=Role.TOTAL)

    # An answer space. The mark tag riding on the end of it is the only part worth keeping:
    # it is what tells segment_qp that the part above it is answerable.
    if _mostly_dots(text) or _ANSWER_EQ.match(text):
        tag = _MARK_TAG.search(text)
        if tag:
            return line.shifted(text=f"[{tag[1]}]", role=Role.MARK_TAG)
        report.dropped["answer space"] += 1
        return line.shifted(text="", role=Role.ANSWER_SPACE)

    if _CAPTION.match(text):
        return line.shifted(text=text, role=Role.CAPTION)

    if (len(text) <= _LABEL_CHARS and len(text.split()) <= _LABEL_WORDS
            and not text.endswith(".") and _in_drawing(line, regions)):
        return line.shifted(text=text, role=Role.FIGURE_LABEL)

    # A stray run of dots inside a line of prose ("name .......... of the enzyme") is
    # answer space too, but the prose around it is the question.
    if _DOTS.search(text):
        text = _DOTS.sub(" ", text).strip()
        text = re.sub(r"[ \t]+", " ", text)
        if not text:
            return line.shifted(text="", role=Role.ANSWER_SPACE)
    return line.shifted(text=text)

def clean(doc: Document) -> CleanReport:
    """Rewrite doc.pages in place and say what was taken out."""
    report = CleanReport()
    margin = _margin(doc)
    columns = _body_columns(doc)
    running = _running(doc, margin, columns)
    for page in doc.pages:
        regions = page.figure_regions()
        kept: list[Line] = []
        for line in page.lines:
            out = _classify(line, page, running, margin, columns, regions, report)
            if out is not None:
                kept.append(out)
        page.lines = kept
        if not any(l.text for l in kept):
            report.pages_emptied.append(page.number)
            if page.images or page.drawings:
                report.image_only_pages.append(page.number)
    if report.image_only_pages:
        report.warnings.append(
            f"{doc.source}: {len(report.image_only_pages)} page(s) hold only a picture "
            f"({', '.join(map(str, report.image_only_pages))}). "
            "Nothing inside them is read: there is no OCR in this version")
    return report
