"""The only module that issues SQL.

Routes, the tutor and the retriever call these methods; none of them opens a session.
Keeping that true is what makes the user_id rule enforceable in one place rather than in
every query someone writes later, and it is what makes moving off SQLite a change to one
file instead of an archaeology project.

Every read that takes an id also takes the user it is being read for. Today that is
always "local" and the check always passes. The point is that the check exists, so that
the day a second user does, a chat id in a request is still not permission to read
someone else's chat.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings, get_settings
from .models import (LOCAL_USER, Base, Chat, Correction, CorrectionStatus, EvalRun,
                     Feedback, Message, Rating)

@dataclass
class ChatSummary:
    id: int
    subject: str
    title: str
    updated_at: datetime
    messages: int

class Repo:
    def __init__(self, url: str) -> None:
        # check_same_thread: uvicorn answers requests on a threadpool, and the default
        # would refuse a connection opened on another thread.
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, future=True, connect_args=connect_args)
        self._session = sessionmaker(self.engine, expire_on_commit=False, future=True)
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self):
        session: Session = self._session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # ------------------------------------------------------------------ chats
    def create_chat(self, subject: str, title: str = "", user_id: str = LOCAL_USER) -> int:
        with self.session() as s:
            chat = Chat(subject=subject, title=title[:200], user_id=user_id)
            s.add(chat)
            s.flush()
            return chat.id

    def list_chats(self, user_id: str = LOCAL_USER, limit: int = 50) -> list[ChatSummary]:
        with self.session() as s:
            rows = s.scalars(select(Chat).where(Chat.user_id == user_id)
                             .order_by(Chat.updated_at.desc()).limit(limit)).all()
            return [ChatSummary(c.id, c.subject, c.title, c.updated_at, len(c.messages))
                    for c in rows]

    def get_chat(self, chat_id: int, user_id: str = LOCAL_USER) -> Chat | None:
        with self.session() as s:
            chat = s.get(Chat, chat_id)
            if chat is None or chat.user_id != user_id:
                return None
            _ = chat.messages                     # load before the session closes
            return chat

    def history(self, chat_id: int, turns: int, user_id: str = LOCAL_USER) -> list[dict[str, str]]:
        """The last `turns` question/answer pairs, oldest first, for the prompt."""
        chat = self.get_chat(chat_id, user_id)
        if chat is None:
            return []
        messages = [{"role": m.role, "content": m.content} for m in chat.messages]
        return messages[-turns * 2:] if turns > 0 else []

    def delete_chat(self, chat_id: int, user_id: str = LOCAL_USER) -> bool:
        with self.session() as s:
            chat = s.get(Chat, chat_id)
            if chat is None or chat.user_id != user_id:
                return False
            s.delete(chat)
            return True

    # --------------------------------------------------------------- messages
    def add_message(self, chat_id: int, role: str, content: str, coverage: str | None = None,
                    top_similarity: float | None = None, citations: list[str] | None = None,
                    user_id: str = LOCAL_USER) -> int:
        with self.session() as s:
            message = Message(chat_id=chat_id, role=role, content=content, coverage=coverage,
                              top_similarity=top_similarity,
                              citations="\n".join(citations or []), user_id=user_id)
            s.add(message)
            chat = s.get(Chat, chat_id)
            if chat is not None:
                chat.updated_at = datetime.now(timezone.utc)
                if not chat.title and role == "user":
                    chat.title = content[:200]
            s.flush()
            return message.id

    def get_message(self, message_id: int, user_id: str = LOCAL_USER) -> Message | None:
        with self.session() as s:
            message = s.get(Message, message_id)
            return message if message is not None and message.user_id == user_id else None

    # --------------------------------------------------------------- feedback
    def rate(self, message_id: int, rating: Rating | str, user_id: str = LOCAL_USER) -> int:
        """One rating per answer per user: a second one replaces the first."""
        value = rating.value if isinstance(rating, Rating) else str(rating)
        with self.session() as s:
            row = s.scalar(select(Feedback).where(Feedback.message_id == message_id,
                                                  Feedback.user_id == user_id))
            if row is None:
                row = Feedback(message_id=message_id, rating=value, user_id=user_id)
                s.add(row)
            else:
                row.rating = value
            s.flush()
            return row.id

    def ratings_for(self, message_ids: list[int], user_id: str = LOCAL_USER) -> dict[int, str]:
        if not message_ids:
            return {}
        with self.session() as s:
            rows = s.scalars(select(Feedback).where(Feedback.message_id.in_(message_ids),
                                                    Feedback.user_id == user_id)).all()
            return {r.message_id: r.rating for r in rows if r.rating}

    # ------------------------------------------------------------ corrections
    def add_correction(self, subject: str, question: str, text: str,
                       message_id: int | None = None, auto_approve: bool = False,
                       user_id: str = LOCAL_USER) -> Correction:
        with self.session() as s:
            correction = Correction(
                subject=subject, question=question, text=text, message_id=message_id,
                user_id=user_id,
                status=(CorrectionStatus.APPROVED if auto_approve
                        else CorrectionStatus.PENDING).value,
                approved_at=datetime.now(timezone.utc) if auto_approve else None)
            s.add(correction)
            s.flush()
            s.expunge(correction)
            return correction

    def list_corrections(self, status: str | None = None,
                         user_id: str = LOCAL_USER) -> list[Correction]:
        with self.session() as s:
            query = select(Correction).where(Correction.user_id == user_id)
            if status:
                query = query.where(Correction.status == status)
            rows = s.scalars(query.order_by(Correction.created_at.desc())).all()
            for row in rows:
                s.expunge(row)
            return rows

    def approve_correction(self, correction_id: int,
                           user_id: str = LOCAL_USER) -> Correction | None:
        with self.session() as s:
            row = s.get(Correction, correction_id)
            if row is None or row.user_id != user_id:
                return None
            row.status = CorrectionStatus.APPROVED.value
            row.approved_at = datetime.now(timezone.utc)
            s.flush()
            s.expunge(row)
            return row

    def set_correction_chunk(self, correction_id: int, chunk_id: str) -> None:
        with self.session() as s:
            row = s.get(Correction, correction_id)
            if row is not None:
                row.chunk_id = chunk_id

    # ------------------------------------------------------------- eval runs
    def add_eval_run(self, split: str, model: str, embed_model: str, cases: int,
                     passed: int, report: dict[str, Any], scored: bool = True,
                     user_id: str = LOCAL_USER) -> int:
        with self.session() as s:
            run = EvalRun(split=split, model=model, embed_model=embed_model, cases=cases,
                          passed=passed, scored=scored, user_id=user_id,
                          report=json.dumps(report))
            s.add(run)
            s.flush()
            return run.id

    def list_eval_runs(self, limit: int = 20, user_id: str = LOCAL_USER) -> list[EvalRun]:
        with self.session() as s:
            rows = s.scalars(select(EvalRun).where(EvalRun.user_id == user_id)
                             .order_by(EvalRun.created_at.desc()).limit(limit)).all()
            for row in rows:
                s.expunge(row)
            return rows

def get_repo(settings: Settings | None = None) -> Repo:
    settings = settings or get_settings()
    settings.var_dir.mkdir(parents=True, exist_ok=True)
    return Repo(settings.db_url)
