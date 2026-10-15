"""Score every system's outputs against the human labels, with 95% bootstrap confidence intervals.

Run:  python -m src.eval.score --set dev          (or --set golden)

Reads data/outputs/<system>_<set>.jsonl for every system found, and the latest labels.
Writes data/outputs/scores_<set>.json and docs/results_<set>.md.

Metrics (per system):
  escalation recall / precision / F1  - "should escalate" is the positive class
  auto-handled %                      - share of cases the system answers on its own
  missed critical                     - missed escalations whose gold reason is legal, account or money
  reason accuracy                     - among gold escalations the system escalated: same policy reason
                                        (layer-3 gate reasons such as low_confidence never match)
  intent accuracy / macro-F1          - 16 labels (15 intents + other)
Slices: overall, the stratified slice alone, and the stratified slice reweighted to natural traffic
(the headline must not be flattered by the risk-enriched and hard slices; decision 15).
Systems that did not cover every labelled case are reported with their coverage and flagged as partial.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml
from sklearn.metrics import f1_score

from src.golden.store import latest_labels, read_jsonl

CRITICAL = {"legal_or_safety", "account_security", "money_dispute"}
ORDER = ["agent", "b2", "b1", "b0", "b0_always"]
N_BOOT = 2000


def _rows(outputs: list[dict], labels: dict, cases: dict) -> list[dict]:
    rows = []
    for o in outputs:
        g = labels.get(o["case_id"])
        if g is None:
            continue
        rows.append({
            "gold_esc": g["should_escalate"] == "yes", "pred_esc": o["route"] == "escalate",
            "gold_reason": g["escalation_reason"], "pred_reason": o.get("reason_code"),
            "gold_intent": g["intent"], "pred_intent": o.get("intent"),
            "slice": cases[o["case_id"]].get("slice", "stratified"),
            "weight": float(cases[o["case_id"]].get("weight", 1.0) or 1.0),
        })
    return rows


def _metrics(rows: list[dict], w: np.ndarray | None = None) -> dict:
    if not rows:
        return {}
    w = np.ones(len(rows)) if w is None else w
    ge = np.array([r["gold_esc"] for r in rows])
    pe = np.array([r["pred_esc"] for r in rows])
    tp, fn, fp = (w * (ge & pe)).sum(), (w * (ge & ~pe)).sum(), (w * (~ge & pe)).sum()
    rec = tp / (tp + fn) if tp + fn else float("nan")
    prec = tp / (tp + fp) if tp + fp else float("nan")
    out = {
        "escalation_recall": rec,
        "escalation_precision": prec,
        "escalation_f1": 2 * prec * rec / (prec + rec) if prec + rec and not np.isnan(prec + rec) else float("nan"),
        "auto_handled": (w * ~pe).sum() / w.sum(),
        "missed_critical": int(sum(r["gold_esc"] and not r["pred_esc"] and r["gold_reason"] in CRITICAL for r in rows)),
    }
    caught = [r for r in rows if r["gold_esc"] and r["pred_esc"]]
    out["reason_accuracy"] = (np.mean([r["gold_reason"] == r["pred_reason"] for r in caught])
                              if caught else float("nan"))
    if all(r["pred_intent"] is not None for r in rows):
        gi = [r["gold_intent"] for r in rows]
        pi = [r["pred_intent"] for r in rows]
        out["intent_accuracy"] = float(np.average([a == b for a, b in zip(gi, pi)], weights=w))
        out["intent_macro_f1"] = float(f1_score(gi, pi, average="macro", zero_division=0))
    return {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in out.items()}


def _ci(rows: list[dict], weighted: bool = False, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    n = len(rows)
    keys = ["escalation_recall", "escalation_precision", "auto_handled", "intent_accuracy"]
    draws = {k: [] for k in keys}
    for _ in range(N_BOOT):
        idx = rng.integers(0, n, n)
        sample = [rows[i] for i in idx]
        w = np.array([r["weight"] for r in sample]) if weighted else None
        m = _metrics(sample, w)
        for k in keys:
            if k in m and not np.isnan(m[k]):
                draws[k].append(m[k])
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in draws.items() if v}


def score_set(cfg: dict, which: str) -> dict:
    g = cfg["golden"]
    d = Path(g["out_dir"])
    labels = latest_labels(d / f"{which}_v{g['version']}_labels.jsonl")
    cases = {c["case_id"]: c for c in read_jsonl(d / f"{which}_v{g['version']}_cases.jsonl")}
    out_dir = Path(cfg["agent"]["outputs_dir"])
    found = [s for s in ORDER if (out_dir / f"{s}_{which}.jsonl").exists()]
    result = {"set": which, "n_labelled": len(labels), "systems": {}}
    for s in found:
        rows = _rows(read_jsonl(out_dir / f"{s}_{which}.jsonl"), labels, cases)
        strat = [r for r in rows if r["slice"] == "stratified"]
        result["systems"][s] = {
            "n": len(rows), "complete": len(rows) == len(labels),
            "overall": _metrics(rows), "overall_ci": _ci(rows),
            "stratified": _metrics(strat), "natural_traffic": _metrics(strat, np.array([r["weight"] for r in strat])),
            "natural_traffic_ci": _ci(strat, weighted=True),
            "judge": _judge(out_dir / f"judge_{s}_{which}.jsonl", set(labels)),
        }
    return result


def _judge(path: Path, labelled: set) -> dict | None:
    """Reply quality from the LLM judge: all drafts, and only the drafts that would be sent automatically."""
    rows = [r for r in read_jsonl(path) if "error" not in r and r["case_id"] in labelled]
    if not rows:
        return None
    def rates(rs):
        return {"n": len(rs),
                "pass": sum(r["overall"] == "pass" for r in rs) / len(rs) if rs else float("nan"),
                "unsupported_claim": sum(r["unsupported_claim"] == "yes" for r in rs) / len(rs) if rs else float("nan")}
    return {"all_drafts": rates(rows), "auto_sent": rates([r for r in rows if r["route"] == "auto"]),
            "errors": sum(1 for r in read_jsonl(path) if "error" in r)}


def _pct(v) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{100 * v:.0f}%"


def _with_ci(m: dict, ci: dict, k: str) -> str:
    if k not in m:
        return "—"
    lo_hi = ci.get(k)
    return _pct(m[k]) + (f" ({_pct(lo_hi[0])}–{_pct(lo_hi[1])})" if lo_hi else "")


def to_markdown(res: dict) -> str:
    lines = [f"# Results: {res['set']} set ({res['n_labelled']} labelled cases)", "",
             "Generated by `python -m src.eval.score`. Do not edit by hand. 95% bootstrap intervals in brackets.", "",
             "## All cases", "",
             "| System | n | Esc. recall | Esc. precision | Auto-handled | Missed critical | Reason acc. | Intent acc. | Intent macro-F1 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s, r in res["systems"].items():
        m, ci = r["overall"], r["overall_ci"]
        flag = "" if r["complete"] else " (partial)"
        lines.append(f"| {s}{flag} | {r['n']} | {_with_ci(m, ci, 'escalation_recall')} | {_with_ci(m, ci, 'escalation_precision')} "
                     f"| {_with_ci(m, ci, 'auto_handled')} | {m.get('missed_critical', '—')} | {_pct(m.get('reason_accuracy'))} "
                     f"| {_with_ci(m, ci, 'intent_accuracy')} | {_pct(m.get('intent_macro_f1'))} |")
    lines += ["", "## Stratified slice reweighted to natural traffic", "",
              "The risk-enriched and hard slices are left out and the rest is weighted by topic share, "
              "so this approximates a normal day's traffic.", "",
              "| System | Esc. recall | Esc. precision | Auto-handled | Intent acc. |", "| --- | --- | --- | --- | --- |"]
    for s, r in res["systems"].items():
        m, ci = r["natural_traffic"], r["natural_traffic_ci"]
        lines.append(f"| {s} | {_with_ci(m, ci, 'escalation_recall')} | {_with_ci(m, ci, 'escalation_precision')} "
                     f"| {_with_ci(m, ci, 'auto_handled')} | {_with_ci(m, ci, 'intent_accuracy')} |")
    judged = {s: r["judge"] for s, r in res["systems"].items() if r.get("judge")}
    if judged:
        lines += ["", "## Reply quality (LLM judge; see docs/judge_validation.md for how far to trust it)", "",
                  "| System | Drafts judged | Pass | Unsupported claims | Auto-sent judged | Auto-sent pass | Auto-sent unsupported |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for s, j in judged.items():
            a, t = j["all_drafts"], j["auto_sent"]
            lines.append(f"| {s} | {a['n']} | {_pct(a['pass'])} | {_pct(a['unsupported_claim'])} "
                         f"| {t['n']} | {_pct(t['pass'])} | {_pct(t['unsupported_claim'])} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--set", dest="which", choices=["dev", "golden"], default="dev")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    res = score_set(cfg, a.which)
    out_dir = Path(cfg["agent"]["outputs_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"scores_{a.which}.json").write_text(json.dumps(res, indent=2))
    md = to_markdown(res)
    Path("docs").mkdir(exist_ok=True)
    Path(f"docs/results_{a.which}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
