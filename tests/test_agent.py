import json

import pandas as pd
import pytest

from src.agent import steps
from src.agent.pipeline import run_llm_system
from src.agent.retrieve import Index
from src.agent.rules import rule_reason
from src.llm.client import LLMClient, LLMError, parse_json

CFG = {
    "llm": {"provider": "mock", "models": {}, "temperature": 0, "max_tokens": 700, "cache_dir": "x",
            "min_interval_s": 0, "max_retries": 0},
    "agent": {"retrieval": {"k": 3, "candidates": 10, "min_similarity": 0.0}, "max_reply_chars": 280,
              "low_confidence_max": 2, "ai_signoff": "^AI", "holding_reply": "HOLD"},
}


# ---------- rules: real messages from today's dev labelling ----------
@pytest.mark.parametrize("text,reason", [
    ("Your driver walked into my house without knocking", "legal_or_safety"),
    ("I will file a case in consumer court", "legal_or_safety"),
    ("someone is posting product reviews from my account, my account was hacked", "account_security"),
    ("WHY AM I STUCK IN A CIRCULAR HELL OF PASSWORD RESET", "account_security"),
    ("The payment is deducted 4times also i have not received the cashback", "money_dispute"),
    ("notification saying my item has been delivered. I've been home all day and it hasn't", "money_dispute"),
    ("It has been marked delivered from <USER> yesterday at 6 but has not arrived", "money_dispute"),
    ("The delivery guy was very rude and wasn't ready to accept cash", "conduct_complaint"),
    ("I've been transferred three times, I just gave up on the live chat", "repeat_contact"),
    ("it is the second time in 2 months I don't receive my package in time", "repeat_contact"),
    ("HORSE FUCKING SHIT. I am beyond enraged", "high_anger"),
    ("Package was due Monday, it's Thursday now", None),
    ("How do I cancel Prime?", None),
    ("Ordered 4 Kindles and they sent me a Two Ronnie's DVD", None),
])
def test_rule_reasons(text, reason):
    assert rule_reason(text) == reason


def test_rules_ignore_placeholders_when_counting_caps():
    assert rule_reason("<ORDER_ID> <URL> <USER> where is it") is None


# ---------- client ----------
def test_parse_json_tolerates_fences_and_prose():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(LLMError):
        parse_json("no json here")


def test_cache_hit_and_offline_miss(tmp_path):
    cfg = {**CFG, "llm": {**CFG["llm"], "cache_dir": str(tmp_path)}}
    llm = LLMClient.from_config(cfg)
    first = llm.complete("TASK: classify", 'Customer message:\n"""my package is late"""')
    again = llm.complete("TASK: classify", 'Customer message:\n"""my package is late"""')
    assert first == again and llm.stats == {"cache_hits": 1, "live_calls": 1, "errors": 0}
    offline = LLMClient.from_config(cfg, offline=True)
    assert offline.complete("TASK: classify", 'Customer message:\n"""my package is late"""') == first
    with pytest.raises(LLMError, match="offline"):
        offline.complete("TASK: classify", "never seen")


# ---------- draft checks ----------
def test_check_draft_flags_unsupported_facts():
    ex = [{"customer_text": "where is my refund", "brand_reply": "Refunds can take 3-5 business days <URL>"}]
    assert steps.check_draft("Refunds can take 3-5 business days: <URL>", "refund?", ex, 280) == []
    probs = steps.check_draft("Refunds take 7 days, call 1-800 or visit www.amazon.com", "refund?", [], 280)
    assert any("timeframe" in p for p in probs) and any("web address" in p for p in probs)
    assert steps.check_draft("x" * 300, "", [], 280)[0].startswith("too long")
    assert steps.check_draft("Please share your password", "", [], 280)


# ---------- pipeline with the mock LLM and a tiny TF-IDF index ----------
@pytest.fixture
def tiny_index():
    meta = pd.DataFrame({
        "case_id": ["c1", "c2", "c3"],
        "customer_text": ["my package is late", "where is my refund", "my parcel has not arrived"],
        "brand_reply": ["Sorry it's late! Check here: <URL>", "Sorry! Reach us here: <URL>", "Sorry! Track it here: <URL>"],
    })
    idx = Index("tfidf", meta, None)
    idx.vectors = idx._fit_encode(meta["customer_text"].tolist(), {})
    return idx


def llm(tmp_path):
    return LLMClient.from_config({**CFG, "llm": {**CFG["llm"], "cache_dir": str(tmp_path)}})


def test_auto_reply_gets_ai_signoff(tmp_path, tiny_index):
    rec = run_llm_system({"case_id": "x", "customer_text": "my package is late"}, llm(tmp_path), CFG, tiny_index, "agent")
    assert rec["route"] == "auto" and rec["message_to_customer"].endswith("^AI")
    assert rec["retrieved"] and rec["errors"] == []


def test_failed_check_triggers_one_retry(tmp_path, tiny_index):
    # the mock invents "3-5 business days" for refunds; the post-check rejects it and the retry passes
    rec = run_llm_system({"case_id": "x", "customer_text": "where is my refund"}, llm(tmp_path), CFG, tiny_index, "agent")
    assert rec["draft_attempts"] == 2 and rec["checks_passed"] is True


def test_layer1_beats_layer2_and_escalation_sends_holding_reply(tmp_path, tiny_index):
    rec = run_llm_system({"case_id": "x", "customer_text": "my account was hacked, worst service"},
                         llm(tmp_path), CFG, tiny_index, "agent")
    assert (rec["route"], rec["reason_code"], rec["reason_layer"]) == ("escalate", "account_security", 1)
    assert rec["message_to_customer"] == "HOLD" and rec["draft"]  # draft still produced for the human


def test_llm_failure_is_recorded_and_escalated(tmp_path, tiny_index, monkeypatch):
    def boom(*a, **k):
        raise LLMError("simulated outage")
    monkeypatch.setattr(steps, "classify", boom)
    rec = run_llm_system({"case_id": "x", "customer_text": "my package is late"}, llm(tmp_path), CFG, tiny_index, "agent")
    assert rec["route"] == "escalate" and rec["reason_code"] == "llm_error"
    assert rec["intent"] is None and any("simulated outage" in e for e in rec["errors"])


def test_b2_has_no_retrieval_and_no_layer3_similarity_gate(tmp_path):
    rec = run_llm_system({"case_id": "x", "customer_text": "my package is late"}, llm(tmp_path), CFG, None, "b2")
    assert rec["retrieved"] == [] and rec["reason_code"] != "novel_issue"


def test_classify_system_prompt_contains_the_human_rules():
    s = steps._classify_system()
    assert "Precedence for common overlaps" in s and "money_dispute" in s and "courier_conduct" in s
    assert json.loads(json.dumps(s))  # serialisable for the cache key


def test_daily_limit_stops_instead_of_retrying(tmp_path, monkeypatch):
    from src.llm.client import DailyLimitReached
    c = LLMClient.from_config({**CFG, "llm": {**CFG["llm"], "cache_dir": str(tmp_path), "max_retries": 3}})
    calls = []

    def limited(system, user):
        calls.append(1)
        raise LLMError("groq status 429: Rate limit reached ... tokens per day (TPD): Limit 200000")
    monkeypatch.setattr(c, "_call", limited)
    with pytest.raises(DailyLimitReached):
        c.complete("s", "u")
    assert len(calls) == 1  # no pointless retries


def test_draft_system_prompt_is_identical_across_cases():
    from pathlib import Path
    a = Path("prompts/draft.md").read_text().format(voice=steps.VOICE, max_chars=280)
    assert "{examples}" not in Path("prompts/draft.md").read_text() and "past examples" in a


def test_very_negative_sentiment_escalates_as_high_anger():
    from unittest.mock import patch
    import yaml
    from src.agent import pipeline
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cls = {"intent": "service_complaint", "secondary_intent": None, "unclear": False, "intent_confidence": 5,
           "sentiment": -2, "rationale": "", "llm_escalate": False, "llm_reason": "none"}
    with patch.object(pipeline.steps, "classify", return_value=cls), \
         patch.object(pipeline.steps, "draft", return_value={"reply": "Sorry about this! Please reach us here: <URL>"}), \
         patch.object(pipeline.steps, "check_draft", return_value=[]), \
         patch.object(pipeline, "rule_reason", return_value=None):
        rec = pipeline.run_llm_system({"case_id": "x", "customer_text": "Awful service"}, None, cfg, None, "agent")
    assert rec["route"] == "escalate" and rec["reason_code"] == "high_anger" and rec["reason_layer"] == 3
