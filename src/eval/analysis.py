"""Final analyses of the golden results: what the headline tables can't show.

Run:  python -m src.eval.analysis          (after all golden runs and your blind ratings)
Writes docs/analysis_golden.md and data/outputs/analysis_golden.json.

1. Agent vs. B2 on the SAME cases (paired): escalation decisions differ only on some cases; an exact
   McNemar test on those says whether the agent's extra layers really catch more escalations.
2. Reply quality from YOUR blind ratings, per system, with 95% Wilson intervals (the judge failed validation).
3. Where the agent's unnecessary escalations come from (which layer and reason), and what the
   dev-tuned anger gate costs and buys on golden. This is analysis only: the agent stays frozen.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

import yaml
from scipy.stats import binomtest

from src.eval.rating import latest_ratings, rating_paths
from src.golden.store import latest_labels, read_jsonl


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _pct(x: float) -> str:
    return "—" if x != x else f"{100 * x:.0f}%"


def paired(agent: dict, b2: dict, labels: dict) -> dict:
    ids = [c for c in agent if c in b2 and c in labels]
    gold = [c for c in ids if labels[c]["should_escalate"] == "yes"]
    a_only = sum(agent[c]["route"] == "escalate" and b2[c]["route"] != "escalate" for c in gold)
    b_only = sum(b2[c]["route"] == "escalate" and agent[c]["route"] != "escalate" for c in gold)
    both = sum(agent[c]["route"] == "escalate" and b2[c]["route"] == "escalate" for c in gold)
    p = binomtest(a_only, a_only + b_only, 0.5).pvalue if a_only + b_only else float("nan")
    neg = [c for c in ids if labels[c]["should_escalate"] == "no"]
    fp_a = sum(agent[c]["route"] == "escalate" for c in neg)
    fp_b = sum(b2[c]["route"] == "escalate" for c in neg)
    return {"n_cases": len(ids), "n_gold_escalate": len(gold),
            "recall_agent": (a_only + both) / len(gold) if gold else float("nan"),
            "recall_b2": (b_only + both) / len(gold) if gold else float("nan"),
            "caught_only_by_agent": a_only, "caught_only_by_b2": b_only, "mcnemar_exact_p": p,
            "unneeded_escalations_agent": fp_a, "unneeded_escalations_b2": fp_b, "n_gold_no": len(neg)}


def quality(cfg: dict) -> dict:
    p = rating_paths(cfg)
    key = {r["item"]: r for r in read_jsonl(p["key"])}
    human = latest_ratings(p["ratings"])
    out = {}
    for system in sorted({k["system"] for k in key.values()}):
        rs = [h for i, h in human.items() if key[i]["system"] == system]
        n, k = len(rs), sum(r["overall"] == "pass" for r in rs)
        claims = sum(r["unsupported_claim"] == "yes" for r in rs)
        out[system] = {"n": n, "pass": k / n if n else float("nan"), "pass_ci": wilson(k, n),
                       "unsupported_claim": claims / n if n else float("nan")}
    return out


def false_escalations(agent: dict, labels: dict) -> dict:
    fps = [r for c, r in agent.items() if c in labels and labels[c]["should_escalate"] == "no" and r["route"] == "escalate"]
    by = Counter(f"layer {r.get('reason_layer')}: {r.get('reason_code')}" for r in fps)
    # the dev-tuned anger gate is layer 3 / high_anger
    gate = [(c, r) for c, r in agent.items() if c in labels and r.get("reason_layer") == 3 and r.get("reason_code") == "high_anger"]
    gate_right = sum(labels[c]["should_escalate"] == "yes" for c, _ in gate)
    gold = [c for c in agent if c in labels and labels[c]["should_escalate"] == "yes"]
    esc = {c for c, r in agent.items() if r["route"] == "escalate"}
    esc_no_gate = esc - {c for c, _ in gate}
    def rp(pred):
        tp = sum(c in pred for c in gold)
        return (tp / len(gold) if gold else float("nan"), tp / len(pred) if pred else float("nan"))
    with_gate, without_gate = rp(esc), rp(esc_no_gate)
    return {"n_unneeded": len(fps), "by_cause": dict(by.most_common()),
            "anger_gate": {"fired": len(gate), "correct": gate_right,
                           "recall_precision_with_gate": with_gate, "recall_precision_without_gate": without_gate}}


def compute(cfg: dict) -> dict:
    g = cfg["golden"]
    d = Path(g["out_dir"])
    labels = latest_labels(d / f"golden_v{g['version']}_labels.jsonl")
    out = Path(cfg["agent"]["outputs_dir"])
    agent = {r["case_id"]: r for r in read_jsonl(out / "agent_golden.jsonl")}
    b2 = {r["case_id"]: r for r in read_jsonl(out / "b2_golden.jsonl")}
    return {"paired_agent_vs_b2": paired(agent, b2, labels), "human_quality": quality(cfg),
            "false_escalations": false_escalations(agent, labels)}


def to_markdown(res: dict) -> str:
    p, q, f = res["paired_agent_vs_b2"], res["human_quality"], res["false_escalations"]
    pv = p["mcnemar_exact_p"]
    L = ["# Golden analyses", "", "Generated by `python -m src.eval.analysis`. Do not edit by hand.", "",
         "## 1. Agent vs. B2 (same LLM, no retrieval or extra checks) on the same cases", "",
         f"{p['n_cases']} cases scored by both; {p['n_gold_escalate']} needed a human.", "",
         "| | Agent | B2 |", "| --- | --- | --- |",
         f"| Escalation recall | {_pct(p['recall_agent'])} | {_pct(p['recall_b2'])} |",
         f"| Needed escalations caught by only this system | {p['caught_only_by_agent']} | {p['caught_only_by_b2']} |",
         f"| Unneeded escalations (of {p['n_gold_no']} that didn't need one) | {p['unneeded_escalations_agent']} | {p['unneeded_escalations_b2']} |",
         "", f"Exact McNemar test on the discordant needed escalations: p = {pv:.3f}" + (
             " (the agent catches significantly more)." if pv == pv and pv < 0.05 else
             " (the difference is not statistically significant at 0.05)." if pv == pv else "."), "",
         "## 2. Reply quality from blind human ratings", "",
         "The LLM judge v1 failed validation (see docs/judge_validation.md), so quality comes from the human ratings.", "",
         "| System | Drafts rated | Pass (95% interval) | Unsupported claims |", "| --- | --- | --- | --- |"]
    for s, m in q.items():
        lo, hi = m["pass_ci"]
        L.append(f"| {s} | {m['n']} | {_pct(m['pass'])} ({_pct(lo)}–{_pct(hi)}) | {_pct(m['unsupported_claim'])} |")
    g = f["anger_gate"]
    (rw, pw), (ro, po) = g["recall_precision_with_gate"], g["recall_precision_without_gate"]
    L += ["", "## 3. Where the agent's unnecessary escalations come from", "",
          f"{f['n_unneeded']} cases escalated that didn't need a human:", "",
          "| Cause (router layer: reason) | Cases |", "| --- | --- |"]
    L += [f"| {k} | {v} |" for k, v in f["by_cause"].items()]
    L += ["", "### The dev-tuned anger gate on golden (analysis only; the agent was not changed)", "",
          f"The gate (escalate when the model scores sentiment −2) fired on {g['fired']} cases; "
          f"{g['correct']} of them truly needed a human.", "",
          "| | Escalation recall | Escalation precision |", "| --- | --- | --- |",
          f"| Agent as frozen (with gate) | {_pct(rw)} | {_pct(pw)} |",
          f"| Same run, gate's escalations removed | {_pct(ro)} | {_pct(po)} |", "",
          "Removing the gate is a what-if on golden, so it is evidence for a v2 to be tuned on dev and tested on new data, "
          "not a result in itself."]
    return "\n".join(L) + "\n"


def main() -> None:
    cfg = yaml.safe_load(open("configs/default.yaml"))
    res = compute(cfg)
    Path(cfg["agent"]["outputs_dir"], "analysis_golden.json").write_text(json.dumps(res, indent=2, default=str))
    md = to_markdown(res)
    Path("docs/analysis_golden.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
