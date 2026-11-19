import json

import yaml

from src.eval import judge_calibration as jc
from src.eval import rating


def test_split_is_fixed_and_show_hides_test(tmp_path, capsys):
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path / "g")
    cfg["agent"]["outputs_dir"] = str(tmp_path / "o")
    (tmp_path / "g").mkdir(); (tmp_path / "o").mkdir()
    p = rating.rating_paths(cfg)
    items = [{"item": i, "case_id": f"c{i}", "customer_text": f"tweet{i}", "ideal_action": "a", "draft": f"draft{i}"}
             for i in range(1, 31)]
    p["items"].write_text("".join(json.dumps(x) + "\n" for x in items))
    p["key"].write_text("".join(json.dumps({"item": i, "case_id": f"c{i}", "system": "agent"}) + "\n" for i in range(1, 31)))
    for i in range(1, 31):
        rating.save_rating(p["ratings"], i, {"does_action": "yes", "unsupported_claim": "no", "tone_ok": "yes"})
    s1 = jc.make_split(cfg)
    assert len(s1["calibration"]) == 20 and len(s1["test"]) == 10
    assert jc.make_split(cfg) == s1                      # never redrawn
    jc.show(cfg)
    out = capsys.readouterr().out
    for t in s1["test"]:
        assert f"tweet{t}\n" not in out                  # test drafts never shown


def test_agreement_on_test_split_only(tmp_path):
    from src.eval import agreement
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cfg["golden"]["out_dir"] = str(tmp_path / "g")
    cfg["agent"]["outputs_dir"] = str(tmp_path / "o")
    (tmp_path / "g").mkdir(); (tmp_path / "o").mkdir()
    p = rating.rating_paths(cfg)
    p["key"].write_text("".join(json.dumps({"item": i, "case_id": f"c{i}", "system": "agent"}) + "\n" for i in range(1, 31)))
    p["items"].write_text("".join(json.dumps({"item": i, "case_id": f"c{i}", "customer_text": "t", "ideal_action": "a", "draft": "d"}) + "\n" for i in range(1, 31)))
    for i in range(1, 31):
        rating.save_rating(p["ratings"], i, {"does_action": "yes", "unsupported_claim": "no", "tone_ok": "yes"})
    v = {"does_action": "yes", "unsupported_claim": "no", "tone_ok": "yes", "overall": "pass", "route": "auto"}
    (tmp_path / "o" / "judge_v2_agent_golden.jsonl").write_text(
        "".join(json.dumps({"case_id": f"c{i}", **v}) + "\n" for i in range(1, 31)))
    s = jc.make_split(cfg)
    res = agreement.compute(cfg, "v2", "test")
    assert res["n_paired"] == len(s["test"]) and res["judge"] == "v2"
