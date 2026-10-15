import json

import pytest
import yaml

from src.eval import agreement, rating, score
from src.eval.judge import judge_one, parse_verdict
from src.llm.client import LLMClient, LLMError


def _cfg(tmp_path):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path / "g")
    cfg["agent"]["outputs_dir"] = str(tmp_path / "o")
    cfg["llm"]["cache_dir"] = str(tmp_path / "cache")
    cfg["judge"]["provider"] = "mock"
    cfg["judge"]["rating_sample"] = {"agent": 3, "b2": 2}
    (tmp_path / "g").mkdir(); (tmp_path / "o").mkdir()
    return cfg


def _write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_overall_is_derived_from_the_three_answers():
    v = parse_verdict({"does_action": "yes", "unsupported_claim": "yes", "tone_ok": "yes", "overall": "pass"})
    assert v["overall"] == "fail"
    with pytest.raises(LLMError):
        parse_verdict({"does_action": "maybe", "unsupported_claim": "no", "tone_ok": "yes"})


def test_judge_cache_key_unchanged_for_agent_client(tmp_path):
    cfg = _cfg(tmp_path)
    a = LLMClient.from_config(cfg, provider="mock")
    assert a.extra == {}          # the frozen agent's requests and cache keys are untouched


def test_mock_judge_flags_timeframe(tmp_path):
    llm = LLMClient.for_judge(_cfg(tmp_path))
    assert judge_one(llm, "late", "Apologise", "Sorry! Refunds take 3-5 business days.")["unsupported_claim"] == "yes"
    assert judge_one(llm, "late", "Apologise", "Sorry about this! Reach us here: <URL>")["overall"] == "pass"


def test_rating_flow_end_to_end(tmp_path):
    cfg = _cfg(tmp_path)
    g, o = tmp_path / "g", tmp_path / "o"
    v = cfg["golden"]["version"]
    cases = [{"case_id": f"c{i}", "order": i, "slice": "stratified", "weight": 1, "customer_text": f"text {i}"} for i in range(8)]
    labels = [{"case_id": f"c{i}", "intent": "x", "should_escalate": "no", "escalation_reason": "none",
               "ideal_action": "Apologise and help."} for i in range(8)]
    _write(g / f"golden_v{v}_cases.jsonl", cases)
    _write(g / f"golden_v{v}_labels.jsonl", labels)
    for s in ("agent", "b2"):
        _write(o / f"{s}_golden.jsonl", [{"case_id": f"c{i}", "intent": "x", "route": "auto", "reason_code": "none",
                                          "draft": "Sorry! Reach us here: <URL>" if i % 2 else "Sorry, refund in 3 days."}
                                         for i in range(8)])
    llm = LLMClient.for_judge(cfg)
    for s in ("agent", "b2"):
        rows = []
        for r in map(json.loads, open(o / f"{s}_golden.jsonl")):
            rows.append({"case_id": r["case_id"], "system": s, "route": r["route"],
                         **judge_one(llm, "t", "a", r["draft"])})
        _write(o / f"judge_{s}_golden.jsonl", rows)
    n = rating.build_sample(cfg)
    assert n == 5
    items = [json.loads(l) for l in open(rating.rating_paths(cfg)["items"])]
    assert "system" not in items[0]                       # blind
    assert len({i["case_id"] for i in items}) == 5        # one draft per case
    for it in items:
        bad = "3 days" in it["draft"]
        rating.save_rating(rating.rating_paths(cfg)["ratings"], it["item"],
                           {"does_action": "yes", "unsupported_claim": "yes" if bad else "no", "tone_ok": "yes"})
    res = agreement.compute(cfg)
    assert res["n_paired"] == 5 and res["per_question"]["unsupported_claim"]["agreement"] == 1.0
    with pytest.raises(SystemExit):
        rating.build_sample(cfg)                          # sample is fixed once ratings exist
    sc = score.score_set(cfg, "golden")
    assert sc["systems"]["agent"]["judge"]["all_drafts"]["n"] == 8
    assert "Reply quality" in score.to_markdown(sc)
