"""POST /api/feedback -- a thumbs rating, or a written fix.

A written fix is the learning half of corrective RAG. It starts as pending; with
BIOBOT_AUTO_APPROVE=true -- the local default, for the one person using this on their
own laptop -- it is approved on the spot and embedded into the same collection, so the
very next question in that subject retrieves it first.

Turn auto-approve off the moment anyone else can reach the app. An unapproved
correction is a stranger's opinion about what a mark scheme says.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ...learn.corrections import publish_correction
from ..deps import Services, services
from ..schemas import FeedbackIn, FeedbackOut

router = APIRouter()

@router.post("/feedback")
def feedback(body: FeedbackIn, svc: Services = Depends(services)) -> FeedbackOut:
    message = svc.repo.get_message(body.message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="no such message")
    if body.rating not in (None, "up", "down"):
        raise HTTPException(status_code=422, detail="rating must be 'up' or 'down'")
    if body.rating:
        svc.repo.rate(body.message_id, body.rating)
    if not body.correction or not body.correction.strip():
        return FeedbackOut(ok=True, message="Thanks -- rating saved.")

    chat = svc.repo.get_chat(message.chat_id)
    question = next((m.content for m in reversed(chat.messages)
                     if m.role == "user" and m.id < message.id), "")
    correction = svc.repo.add_correction(
        subject=chat.subject, question=question, text=body.correction.strip(),
        message_id=body.message_id, auto_approve=svc.settings.auto_approve)
    if correction.status != "approved":
        return FeedbackOut(ok=True, correction_id=correction.id, status=correction.status,
                           message="Saved. It will be used once it is approved.")
    chunk_id = publish_correction(correction, svc.store, svc.embedder.embed, svc.repo,
                                  svc.embedder.count_tokens)
    return FeedbackOut(ok=True, correction_id=correction.id, status="approved",
                       chunk_id=chunk_id,
                       message="Saved and indexed. The next question on this topic will "
                               "use it first.")
