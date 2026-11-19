import json

import yaml

from src.eval.self_agreement import compute, to_markdown


def test_self_agreement(tmp_path):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path)
    v = cfg["golden"]["version"]
    cases = [{"case_id": f"c{i}", "order": i} for i in range(4)]
    first = [{"case_id": f"c{i}", "intent": "a" if i < 2 else "b", "should_escalate": "no",
              "escalation_reason": "none"} for i in range(4)]
    second = [dict(r) for r in first[:3]]
    second[2] = {**second[2], "intent": "a", "should_escalate": "yes", "escalation_reason": "high_anger"}
    for name, rows in [("cases", cases), ("labels", first), ("relabels", second)]:
        (tmp_path / f"golden_v{v}_{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = compute(cfg)
    assert res["n"] == 3
    assert abs(res["fields"]["intent"]["agreement"] - 2 / 3) < 1e-3
    assert res["disagreements"][0]["order"] == 2
    assert "#2" in to_markdown(res)
