"""Pick sample tickets for demo accounts from the golden test set, with the evaluated agent's real decisions.

Run:  python scripts/export_samples.py      (writes server/samples.json)

Loading samples costs no model calls: each sample carries the decision the frozen agent made during the
evaluation run. Chosen by rule (spread across routes and reasons, short enough to read), not by hand.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.golden.store import read_jsonl  # noqa: E402

N_AUTO, N_ESCALATE = 6, 8
OUT = ROOT / "server" / "samples.json"


def main() -> None:
    cases = {c["case_id"]: c for c in read_jsonl(ROOT / "data" / "golden" / "golden_v1_cases.jsonl")}
    outs = sorted(read_jsonl(ROOT / "data" / "outputs" / "agent_golden.jsonl"), key=lambda r: cases[r["case_id"]]["order"])
    picked, reasons_seen, n_auto = [], set(), 0
    for r in outs:
        text = cases[r["case_id"]]["customer_text"]
        if not (30 <= len(text) <= 240) or not r.get("draft") or r.get("intent") is None:
            continue
        if r["route"] == "auto" and n_auto < N_AUTO:
            n_auto += 1
        elif r["route"] == "escalate" and r["reason_code"] not in reasons_seen and \
                sum(p["route"] == "escalate" for p in picked) < N_ESCALATE:
            reasons_seen.add(r["reason_code"])
        else:
            continue
        picked.append({"text": text, "route": r["route"], "reason": r["reason_code"], "layer": r["reason_layer"],
                       "intent": r["intent"], "confidence": r["intent_confidence"], "sentiment": r["sentiment"],
                       "rationale": r.get("rationale"), "draft": r["draft"]})
    OUT.write_text(json.dumps(picked, indent=1, ensure_ascii=False))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(picked)} samples "
          f"({sum(p['route'] == 'auto' for p in picked)} auto, {sum(p['route'] == 'escalate' for p in picked)} escalated)")


if __name__ == "__main__":
    main()
