"""Corrections waiting for approval, the eval runner, and what the store currently holds.

Localhost only, like the rest of the app. These are the controls for the person running
it, not an admin panel for anybody else.
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ...learn.corrections import publish_correction
from ..deps import Services, services
from ..schemas import CorrectionOut, StatusOut

router = APIRouter()

@router.get("/status")
def status(svc: Services = Depends(services)) -> StatusOut:
    try:
        chunks = svc.store.count()
    except Exception:
        chunks = 0
    return StatusOut(
        chunks=chunks, collection=svc.settings.collection,
        embed_model=svc.settings.embed_model, ollama_model=svc.settings.ollama_model,
        ollama_ready=svc.ollama_ready, ollama_error=svc.ollama_error,
        subjects=["biology", "chemistry", "physics"],
        auto_approve=svc.settings.auto_approve,
        sim_strong=svc.settings.sim_strong, sim_weak=svc.settings.sim_weak,
        top_k=svc.settings.top_k)

@router.get("/admin/corrections")
def corrections(status: str | None = None,
                svc: Services = Depends(services)) -> list[CorrectionOut]:
    return [CorrectionOut(id=c.id, subject=c.subject, question=c.question, text=c.text,
                          status=c.status, chunk_id=c.chunk_id, created_at=c.created_at)
            for c in svc.repo.list_corrections(status=status)]

@router.post("/admin/corrections/{correction_id}/approve")
def approve(correction_id: int, svc: Services = Depends(services)) -> CorrectionOut:
    correction = svc.repo.approve_correction(correction_id)
    if correction is None:
        raise HTTPException(status_code=404, detail="no such correction")
    # The row was detached from the session before it was published, so the chunk id
    # that publishing wrote to the database is not on this copy of it.
    chunk_id = publish_correction(correction, svc.store, svc.embedder.embed, svc.repo,
                                  svc.embedder.count_tokens)
    return CorrectionOut(id=correction.id, subject=correction.subject,
                         question=correction.question, text=correction.text,
                         status=correction.status, chunk_id=chunk_id,
                         created_at=correction.created_at)

@router.post("/admin/eval")
def start_eval(background: BackgroundTasks, split: str = "holdout",
               svc: Services = Depends(services)) -> dict[str, str]:
    from ...evals.run import run_eval
    if split not in ("holdout", "practice"):
        raise HTTPException(status_code=422, detail="split must be 'holdout' or 'practice'")
    background.add_task(run_eval, svc.settings, svc.repo, svc.store, svc.embedder, split)
    return {"status": "started", "split": split,
            "note": "Only the held-out split counts as a score."}
