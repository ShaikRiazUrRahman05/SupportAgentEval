import yaml

from src.agent.live import triage
from src.llm.client import LLMClient


def _cfg(tmp_path):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["llm"]["cache_dir"] = str(tmp_path)
    return cfg


def test_routine_message_is_auto_sent(tmp_path):
    cfg = _cfg(tmp_path)
    r = triage("Where is my package? It was due yesterday", LLMClient.from_config(cfg, provider="mock"), cfg)
    assert r["route"] == "auto" and r["reason"] == "none"
    assert r["message_to_customer"].endswith(cfg["agent"]["ai_signoff"])
    assert [s["step"] for s in r["steps"]] == ["rules", "classify", "draft"]


def test_rule_escalates_with_layer_and_holding_reply(tmp_path):
    cfg = _cfg(tmp_path)
    r = triage("Tracking says delivered but I never got it, I'm going to sue",
               LLMClient.from_config(cfg, provider="mock"), cfg)
    assert r["route"] == "escalate" and r["layer"] == 1 and r["reason"] == "legal_or_safety"
    assert r["message_to_customer"] == cfg["agent"]["holding_reply"]
    assert r["draft"]                                   # the human still gets a draft
