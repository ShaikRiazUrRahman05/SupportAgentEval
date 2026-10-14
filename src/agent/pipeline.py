"""The agent and the LLM baseline, end to end, for one case.

Every system returns the same record shape, so the evaluation (Phase 5) treats them alike:
  intent, secondary_intent, unclear, intent_confidence, sentiment,
  route (auto | escalate), reason_code, reason_layer, rationale,
  draft, checks_passed, check_problems, retrieved, message_to_customer, errors

Router (agent): the case escalates if ANY layer fires; the reason recorded is the first that fired.
  layer 1  rules (src/agent/rules.py)        -> a policy reason
  layer 2  LLM assessment (classify step)     -> a policy reason
  layer 3  gates                              -> llm_error | high_anger (sentiment) | low_confidence | novel_issue | draft_failed_checks
Auto-handled replies get the automated sign-off; escalated cases get the holding reply now and the
draft goes to a human (decision 18).
"""
from __future__ import annotations

from src.agent import steps
from src.agent.retrieve import Index
from src.agent.rules import rule_reason
from src.llm.client import DailyLimitReached, LLMClient, LLMError


def _base(case: dict, system: str) -> dict:
    return {"case_id": case["case_id"], "system": system, "intent": None, "secondary_intent": None,
            "unclear": None, "intent_confidence": None, "sentiment": None, "route": None,
            "reason_code": None, "reason_layer": None, "rationale": None, "draft": None,
            "checks_passed": None, "check_problems": [], "draft_attempts": 0, "retrieved": [],
            "message_to_customer": None, "errors": []}


def finalise(rec: dict, cfg: dict) -> dict:
    a = cfg["agent"]
    if rec["route"] == "auto":
        rec["message_to_customer"] = f"{rec['draft']} {a['ai_signoff']}"
    else:
        rec["message_to_customer"] = a["holding_reply"]
    return rec


def run_llm_system(case: dict, llm: LLMClient, cfg: dict, index: Index | None, system: str) -> dict:
    """system='agent' (retrieval + all three router layers) or 'b2' (no retrieval, layers 1-2 only)."""
    a = cfg["agent"]
    text = case["customer_text"]
    rec = _base(case, system)
    use_retrieval = system == "agent"

    # layer 1
    l1 = rule_reason(text)

    # classify (layer 2 input)
    cls = None
    try:
        cls = steps.classify(llm, text)
        rec.update({k: cls[k] for k in ["intent", "secondary_intent", "unclear", "intent_confidence",
                                        "sentiment", "rationale"]})
    except DailyLimitReached:
        raise
    except LLMError as e:
        rec["errors"].append(f"classify: {e}")

    # retrieval
    examples: list[dict] = []
    top_sim = None
    if use_retrieval and index is not None:
        examples = index.search(text, k=a["retrieval"]["k"], candidates=a["retrieval"]["candidates"])
        top_sim = examples[0]["similarity"] if examples else 0.0
        rec["retrieved"] = [{"case_id": e["case_id"], "similarity": e["similarity"]} for e in examples]

    # draft, with one retry if the post-checks fail
    feedback = None
    for attempt in (1, 2):
        try:
            d = steps.draft(llm, text, examples, a["max_reply_chars"], feedback)
        except DailyLimitReached:
            raise
        except LLMError as e:
            rec["errors"].append(f"draft attempt {attempt}: {e}")
            break
        rec["draft_attempts"] = attempt
        rec["draft"] = d["reply"]
        problems = steps.check_draft(d["reply"], text, examples, a["max_reply_chars"])
        rec["check_problems"] = problems
        rec["checks_passed"] = not problems
        if not problems:
            break
        feedback = "; ".join(problems)

    # route
    if l1:
        rec.update(route="escalate", reason_code=l1, reason_layer=1)
    elif cls and cls["llm_escalate"]:
        rec.update(route="escalate", reason_code=cls["llm_reason"], reason_layer=2)
    elif cls is None or rec["draft"] is None:
        rec.update(route="escalate", reason_code="llm_error", reason_layer=3)
    elif system == "agent" and cls["sentiment"] <= a.get("anger_sentiment_max", -3):
        # tuned on dev: the model scored 5 of 6 missed high-anger cases at -2 yet didn't flag them
        rec.update(route="escalate", reason_code="high_anger", reason_layer=3)
    elif system == "agent" and cls["intent_confidence"] <= a["low_confidence_max"]:
        rec.update(route="escalate", reason_code="low_confidence", reason_layer=3)
    elif system == "agent" and top_sim is not None and top_sim < a["retrieval"]["min_similarity"]:
        rec.update(route="escalate", reason_code="novel_issue", reason_layer=3)
    elif not rec["checks_passed"]:
        rec.update(route="escalate", reason_code="draft_failed_checks", reason_layer=3)
    else:
        rec.update(route="auto", reason_code="none", reason_layer=None)
    return finalise(rec, cfg)
