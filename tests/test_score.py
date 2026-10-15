import json

import yaml

from src.eval.score import _metrics, score_set, to_markdown


def _row(ge, pe, gr="none", pr="none", gi="a", pi="a", w=1.0, sl="stratified"):
    return {"gold_esc": ge, "pred_esc": pe, "gold_reason": gr, "pred_reason": pr,
            "gold_intent": gi, "pred_intent": pi, "slice": sl, "weight": w}


def test_metrics_basic():
    rows = [_row(True, True, "money_dispute", "money_dispute"), _row(True, False, "legal_or_safety"),
            _row(False, True), _row(False, False, gi="b", pi="a")]
    m = _metrics(rows)
    assert m["escalation_recall"] == 0.5 and m["escalation_precision"] == 0.5
    assert m["auto_handled"] == 0.5 and m["missed_critical"] == 1
    assert m["reason_accuracy"] == 1.0 and m["intent_accuracy"] == 0.75


def test_score_set_end_to_end(tmp_path):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path / "g")
    cfg["agent"]["outputs_dir"] = str(tmp_path / "o")
    (tmp_path / "g").mkdir(); (tmp_path / "o").mkdir()
    v = cfg["golden"]["version"]
    cases, labels, outs = [], [], []
    for i in range(20):
        esc = i % 2 == 0
        cases.append({"case_id": f"c{i}", "order": i, "slice": "stratified" if i < 15 else "hard", "weight": 1 + i})
        labels.append({"case_id": f"c{i}", "intent": "x", "should_escalate": "yes" if esc else "no",
                       "escalation_reason": "high_anger" if esc else "none"})
        outs.append({"case_id": f"c{i}", "intent": "x", "route": "escalate" if esc or i == 1 else "auto",
                     "reason_code": "high_anger" if esc else "none"})
    for name, rows in [(f"dev_v{v}_cases.jsonl", cases), (f"dev_v{v}_labels.jsonl", labels)]:
        (tmp_path / "g" / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
    (tmp_path / "o" / "agent_dev.jsonl").write_text("".join(json.dumps(r) + "\n" for r in outs[:18]))
    res = score_set(cfg, "dev")
    a = res["systems"]["agent"]
    assert a["n"] == 18 and not a["complete"]
    assert a["overall"]["escalation_recall"] == 1.0
    assert "partial" in to_markdown(res)
