import json

import yaml

from src.eval import analysis, rating


def _w(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_analysis_end_to_end(tmp_path):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path / "g")
    cfg["agent"]["outputs_dir"] = str(tmp_path / "o")
    (tmp_path / "g").mkdir(); (tmp_path / "o").mkdir()
    v = cfg["golden"]["version"]
    labels, agent, b2 = [], [], []
    for i in range(20):
        gold = i < 10
        labels.append({"case_id": f"c{i}", "intent": "x", "should_escalate": "yes" if gold else "no",
                       "escalation_reason": "high_anger" if gold else "none"})
        a_esc = gold or i in (10, 11)            # agent: all 10 + 2 false
        b_esc = i < 6                            # b2: 6 of 10
        agent.append({"case_id": f"c{i}", "route": "escalate" if a_esc else "auto",
                      "reason_code": "high_anger" if i in (8, 9, 10) else ("none" if not a_esc else "repeat_contact"),
                      "reason_layer": 3 if i in (8, 9, 10) else (2 if a_esc else None)})
        b2.append({"case_id": f"c{i}", "route": "escalate" if b_esc else "auto"})
    _w(tmp_path / "g" / f"golden_v{v}_labels.jsonl", labels)
    _w(tmp_path / "o" / "agent_golden.jsonl", agent)
    _w(tmp_path / "o" / "b2_golden.jsonl", b2)
    p = rating.rating_paths(cfg)
    _w(p["key"], [{"item": 1, "case_id": "c0", "system": "agent"}, {"item": 2, "case_id": "c1", "system": "b2"}])
    rating.save_rating(p["ratings"], 1, {"does_action": "yes", "unsupported_claim": "no", "tone_ok": "yes"})
    rating.save_rating(p["ratings"], 2, {"does_action": "no", "unsupported_claim": "yes", "tone_ok": "yes"})
    res = analysis.compute(cfg)
    pa = res["paired_agent_vs_b2"]
    assert pa["recall_agent"] == 1.0 and pa["recall_b2"] == 0.6 and pa["caught_only_by_agent"] == 4
    assert pa["unneeded_escalations_agent"] == 2
    assert res["human_quality"]["agent"]["pass"] == 1.0 and res["human_quality"]["b2"]["pass"] == 0.0
    g = res["false_escalations"]["anger_gate"]
    assert g["fired"] == 3 and g["correct"] == 2
    assert g["recall_precision_without_gate"][0] == 0.8
    assert "McNemar" in analysis.to_markdown(res)
