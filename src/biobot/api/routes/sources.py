"""GET /api/sources/{chunk_id} -- the source card behind a citation.

A card shows the original question, the mark scheme that was linked to it and the
cropped figure. It does not show search_text, it does not show the embedding, and it
cannot be used to read a chunk from another subject than the one that was asked: those
are the three things the screen is not allowed to do.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import Services, services
from ..schemas import SourceCard

router = APIRouter()

def card_for(svc: Services, chunk_id: str, similarity: float | None = None) -> SourceCard:
    hit = svc.store.get(chunk_id)
    if hit is None:
        raise HTTPException(status_code=404, detail="no such source")
    meta = hit.metadata
    pages = None
    if meta.get("start_page"):
        start, end = meta.get("start_page"), meta.get("end_page", meta.get("start_page"))
        pages = f"page {start}" if start == end else f"pages {start}-{end}"
    return SourceCard(
        chunk_id=hit.id,
        citation=str(meta.get("citation", hit.id)),
        subject=str(meta.get("subject", "")),
        text=hit.text,
        marks=meta.get("marks"),
        command_word=meta.get("command_word"),
        paper_id=meta.get("paper_id"),
        part_id=meta.get("part_id"),
        pages=pages,
        figure=meta.get("figure"),
        # A raster figure was cropped but never read: the card shows the picture and the
        # answer must not pretend the words inside it were extracted.
        figure_is_image=bool(meta.get("figure_is_image", False)),
        has_mark_scheme=bool(meta.get("has_mark_scheme", False)),
        kind=str(meta.get("kind", "qp")),
        similarity=similarity)

@router.get("/sources/{chunk_id:path}")
def source(chunk_id: str, svc: Services = Depends(services)) -> SourceCard:
    return card_for(svc, chunk_id)
