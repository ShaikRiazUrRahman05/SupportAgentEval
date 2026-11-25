"""The live demo's agent: the evaluated router, drafting without retrieval.

The golden evaluation showed the router's extra layers make escalation safer (p = 0.016 vs the plain
LLM), while retrieved examples did not improve the drafts (68% vs 80% acceptable in blind ratings).
The demo therefore runs:
  layer 1  rules (src/agent/rules.py)
  layer 2  the LLM's policy decision (classify step)
  layer 3  sentiment, low-confidence, failed-check and LLM-error gates
and drafts like B2 (no retrieved examples). The "no similar past case" gate needs the retrieval index,
so it is not part of the demo. Nothing here changes the frozen, evaluated agent in pipeline.py.
"""
from __future__ import annotations

import time

from src.agent import steps
from src.agent.rules import rule_reason
from src.llm.client import DailyLimitReached, LLMClient, LLMError

MAX_INPUT_CHARS = 600

REASON_TEXT = {
    "legal_or_safety": "Legal threat or a safety issue",
    "account_security": "Account security: possible takeover, scam or lock-out",
    "money_dispute": "Money dispute, or marked delivered but not received",
    "conduct_complaint": "Complaint about a courier's or driver's behaviour",
    "repeat_contact": "The customer has already contacted support about this",
    "high_anger": "The customer is very angry",
    "unclear_need": "It isn't clear what the customer needs",
    "low_confidence": "The model isn't confident about the customer's need",
    "draft_failed_checks": "The drafted reply failed the safety checks",
    "llm_error": "The model didn't return a usable answer",
    "none": "Routine request the reply can handle",
}


def triage(text: str, llm: LLMClient, cfg: dict) -> dict:
    """Run one tweet through the live agent. Raises DailyLimitReached when the API quota is spent."""
    a = cfg["agent"]
    text = text.strip()[:MAX_INPUT_CHARS]
    t0 = time.time()
    steps_log = []

    l1 = rule_reason(text)
    steps_log.append({"step": "rules", "fired": bool(l1), "reason": l1})

    cls, error = None, None
    try:
        cls = steps.classify(llm, text)
    except DailyLimitReached:
        raise
    except LLMError as e:
        error = str(e)[:200]
    steps_log.append({"step": "classify", "ok": cls is not None,
                      "escalate": bool(cls and cls["llm_escalate"]), "reason": cls["llm_reason"] if cls else None})

    reply, problems, feedback = None, [], None
    for _ in (1, 2):
        try:
            d = steps.draft(llm, text, [], a["max_reply_chars"], feedback)
        except DailyLimitReached:
            raise
        except LLMError as e:
            error = error or str(e)[:200]
            break
        reply = d["reply"]
        problems = steps.check_draft(reply, text, [], a["max_reply_chars"])
        if not problems:
            break
        feedback = "; ".join(problems)
    steps_log.append({"step": "draft", "ok": reply is not None, "checks_passed": reply is not None and not problems,
                      "problems": problems})

    if l1:
        route, reason, layer = "escalate", l1, 1
    elif cls and cls["llm_escalate"]:
        route, reason, layer = "escalate", cls["llm_reason"], 2
    elif cls is None or reply is None:
        route, reason, layer = "escalate", "llm_error", 3
    elif cls["sentiment"] <= a.get("anger_sentiment_max", -3):
        route, reason, layer = "escalate", "high_anger", 3
    elif cls["intent_confidence"] <= a["low_confidence_max"]:
        route, reason, layer = "escalate", "low_confidence", 3
    elif problems:
        route, reason, layer = "escalate", "draft_failed_checks", 3
    else:
        route, reason, layer = "auto", "none", None

    return {
        "intent": cls["intent"] if cls else None,
        "secondary_intent": cls["secondary_intent"] if cls else None,
        "confidence": cls["intent_confidence"] if cls else None,
        "sentiment": cls["sentiment"] if cls else None,
        "rationale": cls["rationale"] if cls else None,
        "route": route,
        "reason": reason,
        "reason_text": REASON_TEXT.get(reason, reason),
        "layer": layer,
        "draft": reply,
        "message_to_customer": f"{reply} {a['ai_signoff']}" if route == "auto" else a["holding_reply"],
        "steps": steps_log,
        "error": error,
        "seconds": round(time.time() - t0, 1),
    }
