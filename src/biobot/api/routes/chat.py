"""POST /api/chat -- ask one question and stream the answer.

The server holds no chat state. The history for the prompt is read from the database at
the start of the request and the new pair is written back at the end; between requests
the process remembers nothing, so a reload loses nothing and two tabs cannot disagree.

A follow-up belongs to the same chat: the client sends chat_id, and the turn is graded
again on its way through. There is no continuation path that skips retrieval and keeps
answering from a grade that was decided three questions ago.
"""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ...tutor.agent import Answer
from ...tutor.context import Turn
from ..deps import Services, services
from ..schemas import AnswerOut, ChatRequest
from ..sse import HEADERS, MEDIA_TYPE, event

router = APIRouter()

def _history(svc: Services, chat_id: int | None) -> list[Turn]:
    if chat_id is None:
        return []
    rows = svc.repo.history(chat_id, svc.settings.history_turns)
    return [Turn(role=r["role"], content=r["content"]) for r in rows]

def _events(svc: Services, body: ChatRequest, chat_id: int) -> Iterator[str]:
    history = _history(svc, chat_id if body.chat_id else None)
    svc.repo.add_message(chat_id, "user", body.question)
    yield event("start", {"chat_id": chat_id, "subject": body.subject.value})

    answer: Answer | None = None
    try:
        for piece in svc.tutor.stream(body.question, body.subject, history):
            if isinstance(piece, Answer):
                answer = piece
            else:
                yield event("token", piece)
    except Exception as e:
        # The student gets a sentence, not a traceback; the stream ends cleanly either way.
        yield event("error", {"message": f"The answer could not be generated: {e}"})
        return

    message_id = svc.repo.add_message(
        chat_id, "assistant", answer.text, coverage=answer.coverage.value,
        top_similarity=answer.top_similarity, citations=answer.chunk_ids)
    yield event("done", AnswerOut(
        chat_id=chat_id, message_id=message_id, text=answer.text,
        coverage=answer.coverage, coverage_label=answer.coverage.label,
        top_similarity=answer.top_similarity, citations=answer.citations,
        chunk_ids=answer.chunk_ids, used_correction=answer.used_correction,
        computed=answer.computed).model_dump())

@router.post("/chat")
def chat(body: ChatRequest, svc: Services = Depends(services)) -> StreamingResponse:
    if not svc.ollama_ready:
        raise HTTPException(status_code=503, detail=svc.ollama_error)
    if body.chat_id is not None:
        chat = svc.repo.get_chat(body.chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail="no such chat")
        if chat.subject != body.subject.value:
            # The subject is the retrieval filter, so changing it mid-chat would mean
            # answering from a different corpus than the history was built on.
            raise HTTPException(
                status_code=409,
                detail=f"this chat is about {chat.subject}; start a new chat for "
                       f"{body.subject.value}")
        chat_id = body.chat_id
    else:
        chat_id = svc.repo.create_chat(body.subject.value, body.question)
    return StreamingResponse(_events(svc, body, chat_id),
                             media_type=MEDIA_TYPE, headers=HEADERS)
