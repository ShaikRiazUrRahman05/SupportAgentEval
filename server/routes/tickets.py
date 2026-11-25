"""Tickets: list, create (runs the AI triage), load samples, view one, and record human actions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from server.config import Settings
from server.deps import current_user, get_cfg, get_db
from server.models import Ticket, User
from server.services import ACTIONS, apply_action, load_samples, run_triage, ticket_from_triage, ticket_out, triages_today
from src.agent.live import MAX_INPUT_CHARS
from src.llm.client import DailyLimitReached, LLMError

router = APIRouter()
STATUSES = {"needs_human", "auto_answered", "resolved"}


class TicketIn(BaseModel):
    text: str = Field(min_length=3, max_length=MAX_INPUT_CHARS)


class ActionIn(BaseModel):
    kind: str
    reply_text: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=500)


def _own(db: Session, user: User, ticket_id: int) -> Ticket:
    t = db.scalar(select(Ticket).options(selectinload(Ticket.actions))
                  .where(Ticket.id == ticket_id, Ticket.user_id == user.id))
    if t is None:
        raise HTTPException(404, "Ticket not found.")
    return t


@router.get("")
def list_tickets(status: str | None = Query(None), reason: str | None = Query(None),
                 q: str | None = Query(None, max_length=100),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Ticket).options(selectinload(Ticket.actions)).where(Ticket.user_id == user.id)
    if status:
        if status not in STATUSES:
            raise HTTPException(422, f"Unknown status '{status}'.")
        stmt = stmt.where(Ticket.status == status)
    if reason:
        stmt = stmt.where(Ticket.ai_reason == reason)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Ticket.text.ilike(like), Ticket.intent.ilike(like)))
    rows = db.scalars(stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(200)).all()
    return [ticket_out(t) for t in rows]


@router.post("", status_code=201)
def create_ticket(body: TicketIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                  cfg: Settings = Depends(get_cfg)):
    limit = cfg.demo_daily_triage_limit if user.is_demo else cfg.daily_triage_limit
    if triages_today(db, user) >= limit:
        raise HTTPException(429, f"You've used today's {limit} live triages. The sample tickets and dashboard still work.")
    try:
        r = run_triage(body.text, cfg)
    except DailyLimitReached:
        raise HTTPException(429, "The free model quota for today is used up. Try again tomorrow.") from None
    except LLMError as e:
        raise HTTPException(502, f"The model provider didn't respond properly. Try again. ({str(e)[:100]})") from None
    t = ticket_from_triage(user, body.text.strip(), r)
    db.add(t)
    db.commit()
    return ticket_out(_own(db, user, t.id), full=True)


@router.post("/samples", status_code=201)
def add_samples(user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = load_samples(db, user)
    db.commit()
    return {"added": n}


@router.get("/{ticket_id}")
def get_ticket(ticket_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ticket_out(_own(db, user, ticket_id), full=True)


@router.post("/{ticket_id}/actions", status_code=201)
def act(ticket_id: int, body: ActionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.kind not in ACTIONS:
        raise HTTPException(422, f"Unknown action '{body.kind}'.")
    t = _own(db, user, ticket_id)
    try:
        apply_action(db, t, user, body.kind, body.reply_text, body.note)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    db.commit()
    return ticket_out(_own(db, user, ticket_id), full=True)
