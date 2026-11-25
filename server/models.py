"""Tables: users, tickets (one customer tweet + the AI's decision) and actions (what a human did with it)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from server.db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    tickets: Mapped[list[Ticket]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Ticket(Base):
    """Status: needs_human (AI escalated), auto_answered (AI reply sent), resolved (a human closed it)."""
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="manual")      # manual | sample
    status: Mapped[str] = mapped_column(String(16), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    # the AI's decision, stored as made
    ai_route: Mapped[str] = mapped_column(String(16))                       # auto | escalate
    ai_reason: Mapped[str] = mapped_column(String(32))
    ai_layer: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intent: Mapped[str | None] = mapped_column(String(48), nullable=True)
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sentiment: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    triage_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    triage_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # what went out
    final_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    user: Mapped[User] = relationship(back_populates="tickets")
    actions: Mapped[list[Action]] = relationship(back_populates="ticket", cascade="all, delete-orphan",
                                                 order_by="Action.created_at")


class Action(Base):
    """A human decision on a ticket. Overrides feed the dashboard's override rate."""
    __tablename__ = "actions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))   # send_draft | send_edited | not_needed_human | should_have_escalated | close
    reply_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    ticket: Mapped[Ticket] = relationship(back_populates="actions")
