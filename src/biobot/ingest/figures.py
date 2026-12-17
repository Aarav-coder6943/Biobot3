"""Crop the figures. Do not read them.

A question that says 'Fig. 2.1 shows a trolley...' is unanswerable without the picture,
and the picture is not text. So the drawing beside the caption is cropped to a PNG, the
source card shows it to the student, and the model is told it exists.

What must not happen is the model pretending it read the picture. A vector figure gives
up its labels as text -- '0.6 kg', '30 degrees' -- because they are drawn as text. A
raster figure gives up nothing at all: there is no OCR in this version. Both are cropped
and both are flagged, and the flag is the honest part.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import fitz

from ..models import FigureKind, FigureRef, Paper
from .extract import Bbox, Document, Page, Role

# How much white space to keep around a crop, so labels on the edge are not shaved off.
_PAD = 8.0
# Rendered at twice PDF resolution: readable on a screen without being a huge file.
_ZOOM = 2.0
# How far off the art a label may sit and still be part of the picture. Matches the
# figure-label rule in clean.py, which is where these lines were identified.
_LABEL_REACH = 30.0

@dataclass
class FigureReport:
    cropped: int = 0
    raster: list[str] = field(default_factory=list)       # labels of figures nothing can read
    warnings: list[str] = field(default_factory=list)

def _nearest_region(page: Page, caption_y: float) -> Bbox | None:
    """The drawing a caption belongs to: the one directly above it, since a Cambridge
    caption is printed under its figure."""
    best, best_gap = None, None
    for region in page.figure_regions():
        gap = caption_y - region[3]
        if gap < -20:                       # the caption is above this art: not its caption
            continue
        gap = abs(gap)
        if best_gap is None or gap < best_gap:
            best, best_gap = region, gap
    return best

def _with_labels(page: Page, region: Bbox) -> Bbox:
    """Grow the crop to take in the words printed on the figure.

    A drawing's paths are the curves and the axes; the numbers up the side and the title
    under the axis are text, and clean.py has already picked them out as figure labels.
    Crop to the paths alone and the axis values come out sliced down the middle, which
    is worse than not showing them -- a student reading '0' where the paper says '100'
    is being misled by the source card.
    """
    x0, y0, x1, y1 = region
    for line in page.lines:
        if line.role is not Role.FIGURE_LABEL:
            continue
        dx = max(x0 - line.x1, line.x0 - x1, 0.0)
        dy = max(y0 - line.y1, line.y0 - y1, 0.0)
        if dx <= _LABEL_REACH and dy <= _LABEL_REACH:
            x0, y0 = min(x0, line.x0), min(y0, line.y0)
            x1, y1 = max(x1, line.x1), max(y1, line.y1)
    return (x0, y0, x1, y1)

def _kind(page: Page, region: Bbox) -> FigureKind:
    """Raster when an embedded image covers the region, vector when it is drawn."""
    for x0, y0, x1, y1 in page.image_boxes:
        if x0 <= region[2] and region[0] <= x1 and y0 <= region[3] and region[1] <= y1:
            return FigureKind.RASTER
    return FigureKind.VECTOR

def crop_figures(paper: Paper, doc: Document, out_dir: Path) -> FigureReport:
    """Fill in each FigureRef's box, kind and image path. Writes PNGs under out_dir."""
    report = FigureReport()
    by_page = {p.number: p for p in doc.pages}
    pdf = None
    try:
        for question in paper.questions:
            for figure in question.figures:
                page = by_page.get(figure.page)
                if page is None:
                    continue
                caption_y = next((l.y0 for l in page.lines
                                  if l.text.strip().lower() == figure.label.lower()), None)
                region = _nearest_region(page, caption_y if caption_y is not None else page.height)
                if region is None:
                    report.warnings.append(
                        f"{doc.source}: {figure.label} on page {figure.page} is named in the "
                        "text but no drawing was found beside it")
                    continue
                region = _with_labels(page, region)
                figure.bbox = [round(v, 2) for v in region]
                figure.kind = _kind(page, region)
                if figure.kind is FigureKind.RASTER:
                    report.raster.append(f"{paper.paper_id} {figure.label}")
                if pdf is None:
                    pdf = fitz.open(doc.path)
                name = f"{paper.paper_id}_{figure.label.replace(' ', '').replace('.', '-')}.png"
                target = out_dir / name
                try:
                    _render(pdf, figure, region, target)
                except Exception as e:                   # a bad drawing tree, a full disk
                    report.warnings.append(f"{doc.source}: {figure.label} could not be "
                                           f"cropped ({e})")
                    continue
                figure.image = name
                report.cropped += 1
    finally:
        if pdf is not None:
            pdf.close()
    if report.raster:
        report.warnings.append(
            f"{paper.paper_id}: {len(report.raster)} figure(s) are images, so any words "
            "printed inside them were not read. The answer must not use them")
    return report

def _render(pdf: fitz.Document, figure: FigureRef, region: Bbox, target: Path) -> None:
    page = pdf[figure.page - 1]
    rect = fitz.Rect(region[0] - _PAD, region[1] - _PAD, region[2] + _PAD, region[3] + _PAD)
    rect = rect & page.rect                    # a figure at the edge must not ask for off-page
    target.parent.mkdir(parents=True, exist_ok=True)
    pixmap = page.get_pixmap(matrix=fitz.Matrix(_ZOOM, _ZOOM), clip=rect)
    pixmap.save(target)
