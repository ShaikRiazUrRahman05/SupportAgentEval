"""Export the committed evaluation results into one JSON file for the website (web/src/data/site.json).

Run:  python scripts/export_web_data.py      (or: make web-data)

Everything comes from files already in the repo (scores, analyses, agreement, labels and outputs),
so the site always shows exactly what `make score-golden analysis agreement self-agreement` produces.
Only a handful of test-set tweets are included, already PII-masked.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.golden.store import latest_labels, read_jsonl  # noqa: E402

OUT = ROOT / "web" / "src" / "data" / "site.json"
NAMES = {"agent": "Agent", "b2": "Same LLM, no extra layers", "b1": "TF-IDF + logistic regression",
         "b0": "Never escalate", "b0_always": "Always escalate"}
N_EXAMPLES = 4


def load(name: str) -> dict:
    return json.loads((ROOT / "data" / "outputs" / name).read_text())


def examples() -> list[dict]:
    """A few golden cases that show the router's behaviour, chosen by rule (not by hand)."""
    g = ROOT / "data" / "golden"
    cases = {c["case_id"]: c for c in read_jsonl(g / "golden_v1_cases.jsonl")}
    labels = latest_labels(g / "golden_v1_labels.jsonl")
    agent = {r["case_id"]: r for r in read_jsonl(ROOT / "data" / "outputs" / "agent_golden.jsonl")}
    b2 = {r["case_id"]: r for r in read_jsonl(ROOT / "data" / "outputs" / "b2_golden.jsonl")}
    order = sorted(agent, key=lambda c: cases[c]["order"])

    def pick(pred, kind):
        for cid in order:
            a, lab = agent[cid], labels.get(cid)
            text = cases[cid]["customer_text"]
            if lab and 40 <= len(text) <= 220 and pred(a, lab, b2.get(cid, {})):
                return {"kind": kind, "text": text, "intent": a["intent"], "route": a["route"],
                        "reason": a["reason_code"], "layer": a["reason_layer"], "draft": a["draft"],
                        "human_says": "escalate" if lab["should_escalate"] == "yes" else "auto",
                        "human_reason": lab["escalation_reason"], "plain_llm_route": b2.get(cid, {}).get("route")}
        return None

    picks = [
        pick(lambda a, l, b: a["route"] == "auto" and l["should_escalate"] == "no", "Routine request answered automatically"),
        pick(lambda a, l, b: a["reason_layer"] == 1 and l["should_escalate"] == "yes", "Caught by a policy rule"),
        pick(lambda a, l, b: a["reason_layer"] == 3 and a["reason_code"] == "high_anger" and l["should_escalate"] == "yes"
             and b.get("route") == "auto", "Caught only by the anger gate (the plain LLM missed it)"),
        pick(lambda a, l, b: a["route"] == "escalate" and l["should_escalate"] == "no" and a["reason_layer"] == 1,
             "An unnecessary escalation: a rule over-matched"),
    ]
    return [p for p in picks if p][:N_EXAMPLES]


def _clean(o):
    """JSON has no NaN: write missing values (e.g. precision of a system that never escalates) as null."""
    if isinstance(o, float) and math.isnan(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def main() -> None:
    scores = load("scores_golden.json")
    analysis = load("analysis_golden.json")
    systems = []
    for key, s in scores["systems"].items():
        o, ci = s["overall"], s["overall_ci"]
        systems.append({"key": key, "name": NAMES.get(key, key), "recall": o["escalation_recall"],
                        "recall_ci": ci.get("escalation_recall"), "precision": o.get("escalation_precision"),
                        "auto": o["auto_handled"], "missed_critical": o["missed_critical"],
                        "intent_accuracy": o.get("intent_accuracy")})
    nat = scores["systems"]["agent"]["natural_traffic"]
    site = {
        "n_cases": scores["n_labelled"],
        "systems": systems,
        "natural_traffic": {"recall": nat["escalation_recall"], "auto": nat["auto_handled"]},
        "paired": analysis["paired_agent_vs_b2"],
        "quality": analysis["human_quality"],
        "unneeded": analysis["false_escalations"],
        "judge_all": load("judge_agreement.json"),
        "judge_v1_test": load("judge_agreement_test.json"),
        "judge_v2_test": load("judge_agreement_v2_test.json"),
        "self_agreement": load("self_agreement.json")["fields"],
        "examples": examples(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(_clean(site), indent=1, default=str))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(site['examples'])} examples)")


if __name__ == "__main__":
    main()
