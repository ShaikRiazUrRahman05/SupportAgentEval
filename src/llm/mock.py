"""Offline stand-in for an LLM, used ONLY to test the pipeline without an API key.

Its answers come from crude keyword rules. Results produced with it are never reported.
"""
from __future__ import annotations

import json
import re

KEYWORDS = [
    ("account_security", r"hack|password|log ?in|sign ?in|locked"),
    ("billing_payment", r"charged|charge|payment|debited|deducted"),
    ("delivered_not_received", r"delivered.{0,40}(not|never|haven)"),
    ("refund_or_return", r"refund|return"),
    ("wrong_or_damaged_item", r"broken|damaged|wrong item|defective"),
    ("order_cancel_or_change", r"cancel"),
    ("prime_membership", r"prime"),
    ("delivery_late_or_missing", r"deliver|package|parcel|arriv|late|shipp"),
    ("device_app_support", r"app|kindle|alexa|echo|fire ?stick|fire ?tv"),
    ("packaging_or_feedback", r"box|packag"),
    ("praise_thanks", r"thank|love|great"),
]


def respond(system: str, user: str) -> str:
    msg = user.lower()
    if system.startswith("TASK: classify"):
        intent = next((i for i, p in KEYWORDS if re.search(p, msg)), "other")
        angry = bool(re.search(r"fuck|shit|wtf|worst|useless", msg))
        return json.dumps({"intent": intent, "secondary_intent": None, "unclear": intent == "other",
                           "confidence": 4 if intent != "other" else 2, "sentiment": -2 if angry else -1,
                           "should_escalate": angry, "escalation_reason": "high_anger" if angry else "none",
                           "rationale": f"mock: keyword match for {intent}"})
    if system.startswith("TASK: draft"):
        if "previous draft was rejected" in msg:
            return json.dumps({"reply": "Sorry about this! Please reach out here so we can help: <URL>",
                               "grounding_ids": [], "confidence": 3})
        reply = "Sorry to hear that! Please reach out to us here so we can look into it: <URL>"
        if "refund" in msg:  # deliberately unsupported claim, to exercise the post-check retry
            reply = "Sorry! Refunds take 3-5 business days. Reach us here: <URL>"
        ids = re.findall(r"\[(c\d+)\]", user)[:2]
        return json.dumps({"reply": reply, "grounding_ids": ids, "confidence": 4})
    if system.startswith("TASK: judge"):
        draft = user.split("DRAFT REPLY:", 1)[-1].lower()
        claim = bool(re.search(r"\d+\s?-?\s?\d*\s?(?:business )?days?", draft))
        return json.dumps({"does_action": "partial", "unsupported_claim": "yes" if claim else "no",
                           "tone_ok": "yes", "overall": "fail" if claim else "pass", "reason": "mock verdict"})
    return json.dumps({"error": "unknown task"})
