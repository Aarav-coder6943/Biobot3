"""Reading chats back. The history lives in the database, not in the server."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import Services, services
from ..schemas import ChatOut, ChatSummaryOut, MessageOut

router = APIRouter()

@router.get("/chats")
def list_chats(svc: Services = Depends(services), limit: int = 50) -> list[ChatSummaryOut]:
    return [ChatSummaryOut(id=c.id, subject=c.subject, title=c.title or "(untitled)",
                           updated_at=c.updated_at, messages=c.messages)
            for c in svc.repo.list_chats(limit=limit)]

@router.get("/chats/{chat_id}")
def get_chat(chat_id: int, svc: Services = Depends(services)) -> ChatOut:
    chat = svc.repo.get_chat(chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="no such chat")
    ratings = svc.repo.ratings_for([m.id for m in chat.messages])
    return ChatOut(
        id=chat.id, subject=chat.subject, title=chat.title or "(untitled)",
        updated_at=chat.updated_at,
        messages=[MessageOut(
            id=m.id, role=m.role, content=m.content,
            coverage=m.coverage, top_similarity=m.top_similarity,
            chunk_ids=[c for c in (m.citations or "").splitlines() if c],
            rating=ratings.get(m.id), created_at=m.created_at) for m in chat.messages])

@router.delete("/chats/{chat_id}")
def delete_chat(chat_id: int, svc: Services = Depends(services)) -> dict[str, bool]:
    if not svc.repo.delete_chat(chat_id):
        raise HTTPException(status_code=404, detail="no such chat")
    return {"ok": True}
