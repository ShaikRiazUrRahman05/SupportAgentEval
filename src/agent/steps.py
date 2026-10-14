"""The LLM steps of the agent (classify, draft) and the deterministic checks on a draft."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from src.golden.store import REASONS
from src.llm.client import LLMClient, LLMError

# Measured on 41,970 complete training replies (see projectdecision.md, Phase 4).
VOICE = ("short (median 101 characters), friendly and direct; about half apologise first; "
         "about half point the customer to a help or contact page written as <URL>; "
         "a third ask a clarifying question; rarely asks to DM.")

URL_RAW = re.compile(r"https?://|www\.|\.com\b|\.in\b|\.co\.uk\b", re.I)
MONEY = re.compile(r"[$£€₹]\s?\d|\b\d+(?:\.\d+)?\s?(?:dollars|pounds|euros|rupees|rs\.?|inr)\b", re.I)
DAYS = re.compile(r"\b\d+\s?(?:-\s?\d+\s?)?(?:business |working )?(?:days?|hours?|hrs|weeks?)\b", re.I)
PHONE = re.compile(r"\b\d{3}[\s.-]?\d{3}[\s.-]?\d{4}\b|\b1-?800\b")
ASK_SECRET = re.compile(r"\b(?:password|card number|cvv|full card|pin)\b", re.I)


def doc_sections(path: str, headings: list[str]) -> str:
    """Pull whole '## ' sections out of a markdown doc, so the prompt always matches the human's rules."""
    text = Path(path).read_text()
    parts = re.split(r"(?m)^(?=## )", text)
    keep = [p.strip() for p in parts if any(p.startswith(f"## {h}") for h in headings)]
    missing = [h for h in headings if not any(k.startswith(f"## {h}") for k in keep)]
    if missing:
        raise ValueError(f"{path} is missing sections: {missing}")
    return "\n\n".join(keep)


@lru_cache(maxsize=1)
def _classify_system() -> str:
    """Taxonomy definitions + the labelling rules + the escalation policy, without worked examples.

    Kept compact (~1.6k tokens) because free-tier LLM APIs cap tokens per minute and per day.
    """
    tax = yaml.safe_load(open("src/intents/taxonomy.yaml"))
    taxonomy = "\n".join(f"- {i['id']}: {i['definition']}" for i in tax["intents"])
    return Path("prompts/classify.md").read_text().format(
        taxonomy=taxonomy,
        labelling_guide=doc_sections("docs/labelling_guide.md", ["The four rules", "Precedence for common overlaps"]),
        escalation_policy=doc_sections("docs/escalation_policy.md", ["How to decide, per case", "Boundary rules"]),
    )


def intent_ids() -> list[str]:
    return [i["id"] for i in yaml.safe_load(open("src/intents/taxonomy.yaml"))["intents"]]


def classify(llm: LLMClient, text: str) -> dict:
    """LLM triage. Raises LLMError on failure or an invalid answer; never returns a guessed default."""
    out = llm.complete_json(_classify_system(), f"Customer message:\n\"\"\"{text}\"\"\"")
    ids = intent_ids()
    if out.get("intent") not in ids:
        raise LLMError(f"invalid intent {out.get('intent')!r}")
    sec = out.get("secondary_intent")
    reason = out.get("escalation_reason") or "none"
    esc = bool(out.get("should_escalate"))
    if reason not in REASONS:
        raise LLMError(f"invalid escalation_reason {reason!r}")
    if esc and reason == "none":
        reason = "unclear_need"  # escalation without a stated reason is treated as unclear
    try:
        conf = int(out.get("confidence", 0))
        sent = int(out.get("sentiment", 0))
    except (TypeError, ValueError) as e:
        raise LLMError(f"non-integer confidence/sentiment: {e}") from e
    return {
        "intent": out["intent"],
        "secondary_intent": sec if sec in ids and sec != out["intent"] else None,
        "unclear": bool(out.get("unclear", False)),
        "intent_confidence": max(1, min(5, conf)),
        "sentiment": max(-2, min(2, sent)),
        "llm_escalate": esc,
        "llm_reason": reason if esc else "none",
        "rationale": str(out.get("rationale", ""))[:300],
    }


def format_examples(examples: list[dict]) -> str:
    if not examples:
        return "(no past examples provided)"
    return "\n".join(f"[{e['case_id']}] Customer: {e['customer_text'][:280]}\n    Brand reply: {e['brand_reply'][:280]}"
                     for e in examples)


def draft(llm: LLMClient, text: str, examples: list[dict], max_chars: int, feedback: str | None = None) -> dict:
    # The system prompt is identical for every case (so providers can cache it); examples go last.
    system = Path("prompts/draft.md").read_text().format(voice=VOICE, max_chars=max_chars)
    user = (f"Past cases most similar to this one, with the reply the brand actually sent:\n"
            f"{format_examples(examples)}\n\nCustomer message:\n\"\"\"{text}\"\"\"")
    if feedback:
        user += f"\n\nYour previous draft was rejected: {feedback}. Write a new one that fixes this."
    out = llm.complete_json(system, user)
    reply = str(out.get("reply", "")).strip()
    if not reply:
        raise LLMError("empty reply")
    return {"reply": reply, "grounding_ids": [g for g in out.get("grounding_ids", []) if isinstance(g, str)]}


def check_draft(reply: str, customer_text: str, examples: list[dict], max_chars: int) -> list[str]:
    """Deterministic post-checks. Anything concrete in the reply must appear in the message or examples."""
    problems = []
    if len(reply) > max_chars:
        problems.append(f"too long ({len(reply)} > {max_chars} characters)")
    if URL_RAW.search(reply):
        problems.append("contains a raw web address; use <URL>")
    if ASK_SECRET.search(reply):
        problems.append("asks for a password or card details")
    grounding = " ".join([customer_text] + [e["brand_reply"] + " " + e["customer_text"] for e in examples]).lower()
    for name, pat in [("money amount", MONEY), ("timeframe", DAYS), ("phone number", PHONE)]:
        for m in pat.finditer(reply):
            if m.group(0).lower().strip() not in grounding:
                problems.append(f"{name} '{m.group(0)}' not supported by the message or examples")
    return problems
