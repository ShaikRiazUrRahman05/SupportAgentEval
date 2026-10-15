"""Terminal helper: walk through the cases the checker flags as "not escalated, but the ideal action
hands over", and fix each one in a single keypress. You decide every case; nothing is changed automatically.

Run:  python -m src.golden.fix_handover --set golden
"""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from src.golden.lint import check
from src.golden.store import REASONS, latest_labels, read_jsonl, save

STEMS = [
    "Apologise and ask for the order details so the issue can be looked into.",
    "Apologise for the delay and ask for the order details to check its status.",
    "Apologise and direct them to customer service to sort out the charge.",
    "Apologise and direct them to the returns or replacement page.",
    "Apologise and ask for the device and error details, or direct them to device support.",
    "Answer the question, or direct them to the relevant help page.",
    "Thank them for the feedback and say it will be passed on.",
    "Thank them for the kind words.",
    "Ask what went wrong so they can help.",
]
ESC_REASONS = [r for r in REASONS if r != "none"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--set", dest="which", choices=["dev", "golden"], default="golden")
    a = ap.parse_args()
    g = yaml.safe_load(open(a.config))["golden"]
    d = Path(g["out_dir"])
    labels_path = d / f"{a.which}_v{g['version']}_labels.jsonl"
    cases = {c["case_id"]: c for c in read_jsonl(d / f"{a.which}_v{g['version']}_cases.jsonl")}
    labels = latest_labels(labels_path)
    todo = sorted((cid for cid, r in labels.items()
                   if any("hands over" in m for _, m in check(r, cases[cid]["customer_text"]))),
                  key=lambda cid: cases[cid]["order"])
    print(f"{len(todo)} cases to review. For each: e = escalate, 1-{len(STEMS)} = pick an action, s = skip, q = quit.\n")
    for n, cid in enumerate(todo, 1):
        c, r = cases[cid], labels[cid]
        print("=" * 80)
        print(f"[{n}/{len(todo)}]  #{c['order']}   intent: {r['intent']}")
        print(f"\n  {c['customer_text']}\n")
        for i, s in enumerate(STEMS, 1):
            print(f"  {i}. {s}")
        while True:
            k = input("\n  Your choice (e / 1-9 / s / q): ").strip().lower()
            if k == "q":
                return
            if k == "s":
                break
            if k == "e":
                for i, reason in enumerate(ESC_REASONS, 1):
                    print(f"     {i}. {reason}")
                rk = input("  Reason number: ").strip()
                if rk.isdigit() and 1 <= int(rk) <= len(ESC_REASONS):
                    reason = ESC_REASONS[int(rk) - 1]
                    if reason == "unclear_need" and not (r["intent"] == "other" and r.get("unclear")):
                        print("  unclear_need needs intent `other` + Unclear: fix that one in the app instead.")
                        continue
                    save(labels_path, {**_core(r), "should_escalate": "yes", "escalation_reason": reason}, a.which)
                    print(f"  saved: escalate ({reason})")
                    break
            elif k.isdigit() and 1 <= int(k) <= len(STEMS):
                save(labels_path, {**_core(r), "ideal_action": STEMS[int(k) - 1]}, a.which)
                print("  saved: new action")
                break
            print("  Not a valid choice, try again.")
    print("\nDone. Run: make check-golden")


def _core(r: dict) -> dict:
    keep = ["case_id", "intent", "secondary_intent", "unclear", "sentiment", "should_escalate",
            "escalation_reason", "unsure", "ideal_action", "notes"]
    return {k: r.get(k) for k in keep}


if __name__ == "__main__":
    main()
