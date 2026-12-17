"""Five tables, and a user id on every row.

There are no logins in this build and there is exactly one user, "local". The column is
here anyway, with that default, because adding it later means migrating every row that
already exists and auditing every query that forgot it. A chat id arriving in a request
is not permission to read someone else's chat, and the day that matters the check has
somewhere to go.

A correction is pending or approved. Nothing else: no rejected-but-kept, no draft, no
superseded. Two states are what the learning loop needs and the whole of what it means.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

LOCAL_USER = "local"

def _now() -> datetime:
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    pass

class CorrectionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"

class Rating(str, Enum):
    UP = "up"
    DOWN = "down"

class Chat(Base):
    __tablename__ = "chats"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), default=LOCAL_USER, index=True)
    subject: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
    messages: Mapped[list["Message"]] = relationship(
        back_populates="chat", cascade="all, delete-orphan", order_by="Message.id")

class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(64), default=LOCAL_USER, index=True)
    role: Mapped[str] = mapped_column(String(16))              # user / assistant
    content: Mapped[str] = mapped_column(Text)
    # The grade the answer was given, kept with the answer: a reply is only as good as
    # the coverage it was written under, and that has to survive into the history.
    coverage: Mapped[str | None] = mapped_column(String(16), nullable=True)
    top_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    citations: Mapped[str] = mapped_column(Text, default="")    # one chunk id per line
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    chat: Mapped[Chat] = relationship(back_populates="messages")

class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), default=LOCAL_USER, index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"),
                                            index=True)
    rating: Mapped[str | None] = mapped_column(String(8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="one_rating_per_answer"),)

class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), default=LOCAL_USER, index=True)
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True)
    subject: Mapped[str] = mapped_column(String(16), index=True)
    question: Mapped[str] = mapped_column(Text)        # what was asked
    text: Mapped[str] = mapped_column(Text)            # what it should have said
    status: Mapped[str] = mapped_column(String(16), default=CorrectionStatus.PENDING.value,
                                        index=True)
    chunk_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

class EvalRun(Base):
    __tablename__ = "eval_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), default=LOCAL_USER, index=True)
    split: Mapped[str] = mapped_column(String(32), default="holdout")
    model: Mapped[str] = mapped_column(String(64), default="")
    embed_model: Mapped[str] = mapped_column(String(128), default="")
    cases: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    scored: Mapped[bool] = mapped_column(Boolean, default=True)
    report: Mapped[str] = mapped_column(Text, default="")       # JSON, per subject and section
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
