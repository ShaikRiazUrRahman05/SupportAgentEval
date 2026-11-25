"""Business logic shared by the routes: running the AI triage, sample tickets, and ticket serialisation."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from server.config import ROOT, Settings
from server.models import Action, Ticket, User
from src.agent.live import REASON_TEXT, triage
from src.llm.client import LLMClient

ESCALATE_STATUS = {"auto": "auto_answered", "escalate": "needs_human"}


def iso(dt: datetime | None) -> str | None:
    """ISO 8601 with an explicit UTC offset (SQLite hands back naive datetimes; they are stored as UTC)."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


@lru_cache(maxsize=1)
def agent_config() -> dict:
    cfg = yaml.safe_load(open(ROOT / "configs" / "default.yaml"))
    cfg["llm"]["cache_dir"] = "/tmp/llm-cache"   # serverless file systems are read-only except /tmp
    cfg["llm"]["min_interval_s"] = 0.0            # interactive use: no batch pacing
    cfg["llm"]["max_retries"] = 1
    return cfg


def run_triage(text: str, settings: Settings) -> dict:
    """Raises DailyLimitReached / LLMError; callers turn those into HTTP errors."""
    cfg = agent_config()
    return triage(text, LLMClient.from_config(cfg, provider=settings.llm_provider), cfg)


def ticket_from_triage(user: User, text: str, r: dict, source: str = "manual") -> Ticket:
    cfg = agent_config()["agent"]
    return Ticket(user_id=user.id, text=text, source=source, status=ESCALATE_STATUS[r["route"]],
                  ai_route=r["route"], ai_reason=r["reason"], ai_layer=r["layer"], intent=r.get("intent"),
                  confidence=r.get("confidence"), sentiment=r.get("sentiment"), rationale=r.get("rationale"),
                  draft=r.get("draft"), triage_error=r.get("error"), triage_ms=int(1000 * r.get("seconds", 0)),
                  final_reply=f"{r['draft']} {cfg['ai_signoff']}" if r["route"] == "auto" and r.get("draft") else None)


@lru_cache(maxsize=1)
def _samples() -> list[dict]:
    return json.loads((ROOT / "server" / "samples.json").read_text())


def load_samples(db: Session, user: User) -> int:
    """Add the sample tickets (with the evaluated agent's real decisions) to a user's inbox. No model calls."""
    base = datetime.now(timezone.utc)
    for i, s in enumerate(_samples()):
        r = {**s, "seconds": 0}
        t = ticket_from_triage(user, s["text"], r, source="sample")
        t.created_at = base - timedelta(minutes=7 * (len(_samples()) - i))
        db.add(t)
    return len(_samples())


def triages_today(db: Session, user: User) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    return db.scalar(select(func.count()).select_from(Ticket).where(
        Ticket.user_id == user.id, Ticket.source == "manual", Ticket.created_at >= since)) or 0


def ticket_out(t: Ticket, full: bool = False) -> dict:
    d = {"id": t.id, "text": t.text, "source": t.source, "status": t.status,
         "created_at": iso(t.created_at),
         "ai_route": t.ai_route, "ai_reason": t.ai_reason, "ai_reason_text": REASON_TEXT.get(t.ai_reason, t.ai_reason),
         "ai_layer": t.ai_layer, "intent": t.intent, "confidence": t.confidence, "sentiment": t.sentiment,
         "overridden": any(a.kind in OVERRIDES for a in t.actions)}
    if full:
        d.update(rationale=t.rationale, draft=t.draft, final_reply=t.final_reply, triage_error=t.triage_error,
                 triage_ms=t.triage_ms,
                 actions=[{"id": a.id, "kind": a.kind, "reply_text": a.reply_text, "note": a.note,
                           "created_at": iso(a.created_at)} for a in t.actions])
    return d


# Human actions. Overrides are disagreements with the AI's routing decision.
OVERRIDES = {"not_needed_human", "should_have_escalated"}
ACTIONS = {
    # kind: (allowed from statuses, new status)
    "send_draft": ({"needs_human"}, "resolved"),
    "send_edited": ({"needs_human"}, "resolved"),
    "not_needed_human": ({"needs_human"}, "resolved"),
    "should_have_escalated": ({"auto_answered"}, "needs_human"),
    "close": ({"needs_human", "auto_answered"}, "resolved"),
}


def apply_action(db: Session, t: Ticket, user: User, kind: str, reply_text: str | None, note: str | None) -> Action:
    allowed, new_status = ACTIONS[kind]
    if t.status not in allowed:
        raise ValueError(f"Can't do '{kind}' on a ticket that is {t.status.replace('_', ' ')}.")
    if kind == "send_draft":
        if not t.draft:
            raise ValueError("This ticket has no draft to send.")
        reply_text = t.draft
    if kind == "send_edited" and not (reply_text or "").strip():
        raise ValueError("Write the reply you want to send.")
    if kind == "not_needed_human":
        reply_text = (reply_text or "").strip() or t.draft
    a = Action(user_id=user.id, kind=kind, reply_text=(reply_text or None), note=note or None)
    t.actions.append(a)   # keep the in-session relationship current, not just the foreign key
    t.status = new_status
    if reply_text and kind in ("send_draft", "send_edited", "not_needed_human"):
        t.final_reply = reply_text.strip()
    return a


def _median(xs: list[int]) -> int | None:
    return sorted(xs)[len(xs) // 2] if xs else None


def stats(db: Session, user: User) -> dict:
    tickets = db.scalars(select(Ticket).where(Ticket.user_id == user.id)).all()
    n = len(tickets)
    auto = sum(t.ai_route == "auto" for t in tickets)
    by_reason: dict[str, int] = {}
    by_intent: dict[str, int] = {}
    for t in tickets:
        if t.ai_route == "escalate":
            by_reason[t.ai_reason] = by_reason.get(t.ai_reason, 0) + 1
        if t.intent:
            by_intent[t.intent] = by_intent.get(t.intent, 0) + 1
    reviewed = [t for t in tickets if t.actions]
    overrides = [t for t in tickets if any(a.kind in OVERRIDES for a in t.actions)]
    by_day: dict[str, dict] = {}
    for t in tickets:
        day = t.created_at.date().isoformat()
        e = by_day.setdefault(day, {"day": day, "auto": 0, "escalate": 0})
        e[t.ai_route] += 1
    return {
        "total": n,
        "auto": auto,
        "escalated": n - auto,
        "auto_rate": auto / n if n else None,
        "open": sum(t.status == "needs_human" for t in tickets),
        "resolved": sum(t.status == "resolved" for t in tickets),
        "reviewed": len(reviewed),
        "overrides": len(overrides),
        "override_rate": len(overrides) / len(reviewed) if reviewed else None,
        "overrides_by_kind": {k: sum(any(a.kind == k for a in t.actions) for t in tickets) for k in sorted(OVERRIDES)},
        "by_reason": dict(sorted(by_reason.items(), key=lambda kv: -kv[1])),
        "by_intent": dict(sorted(by_intent.items(), key=lambda kv: -kv[1])),
        "by_day": sorted(by_day.values(), key=lambda e: e["day"]),
        "median_triage_ms": _median([t.triage_ms for t in tickets if t.triage_ms]),
    }
