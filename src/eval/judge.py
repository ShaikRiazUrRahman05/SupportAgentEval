"""LLM judge: grades each system's draft against the human's ideal action.

Run:  python -m src.eval.judge --set golden          (all systems in configs/default.yaml: judge.systems)
      python -m src.eval.judge --set dev --limit 5    (smoke test)

The judge is a different model family from the agent (decision 29), uses the same disk cache as every
other LLM call, and records failures instead of guessing. Writes data/outputs/judge_<system>_<set>.jsonl.
It is validated against your blind ratings (src/eval/agreement.py) before its numbers are trusted.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from src.golden.store import latest_labels, read_jsonl
from src.llm.client import DailyLimitReached, LLMClient, LLMError

FIELDS = {"does_action": {"yes", "partial", "no"}, "unsupported_claim": {"yes", "no"},
          "tone_ok": {"yes", "no"}, "overall": {"pass", "fail"}}
SYSTEM = Path("prompts/judge.md").read_text() if Path("prompts/judge.md").exists() else ""


def judge_user(customer_text: str, ideal_action: str, draft: str) -> str:
    return f"CUSTOMER TWEET:\n{customer_text}\n\nIDEAL ACTION:\n{ideal_action}\n\nDRAFT REPLY:\n{draft}"


def parse_verdict(out: dict) -> dict:
    v = {k: str(out.get(k, "")).strip().lower() for k in FIELDS}
    bad = [k for k, allowed in FIELDS.items() if v[k] not in allowed]
    if bad:
        raise LLMError(f"judge returned invalid fields: {bad}")
    # the rubric defines overall from the other three; enforce it so the judge cannot contradict itself
    v["overall"] = ("pass" if v["does_action"] in ("yes", "partial") and v["unsupported_claim"] == "no"
                    and v["tone_ok"] == "yes" else "fail")
    v["reason"] = str(out.get("reason", ""))[:300]
    return v


def judge_one(llm: LLMClient, customer_text: str, ideal_action: str, draft: str, system: str | None = None) -> dict:
    return parse_verdict(llm.complete_json(system or SYSTEM, judge_user(customer_text, ideal_action, draft)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--set", dest="which", choices=["dev", "golden"], default="dev")
    ap.add_argument("--system", action="append", help="limit to these systems (repeatable)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--provider", help="override judge provider (e.g. mock, for tests)")
    ap.add_argument("--prompt", default="prompts/judge.md", help="judge instructions (v1: prompts/judge.md)")
    ap.add_argument("--tag", default="", help="suffix for output files, e.g. v2 -> judge_v2_<system>_<set>.jsonl")
    ap.add_argument("--only-rated", action="store_true", help="judge only the drafts in your blind rating sample")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    if a.provider:
        cfg["judge"]["provider"] = a.provider
    g = cfg["golden"]
    d = Path(g["out_dir"])
    cases = {c["case_id"]: c for c in read_jsonl(d / f"{a.which}_v{g['version']}_cases.jsonl")}
    labels = latest_labels(d / f"{a.which}_v{g['version']}_labels.jsonl")
    out_dir = Path(cfg["agent"]["outputs_dir"])
    llm = LLMClient.for_judge(cfg, offline=a.offline)
    prompt = Path(a.prompt).read_text()
    summary = {}
    for system in a.system or cfg["judge"]["systems"]:
        src = out_dir / f"{system}_{a.which}.jsonl"
        if not src.exists():
            print(f"skip {system}: no outputs yet ({src})")
            continue
        recs = [r for r in read_jsonl(src) if r["case_id"] in labels and r.get("draft")]
        if a.only_rated:
            from src.eval.rating import rating_paths
            rated = {k["case_id"] for k in read_jsonl(rating_paths(cfg)["key"]) if k["system"] == system}
            recs = [r for r in recs if r["case_id"] in rated]
        recs.sort(key=lambda r: cases[r["case_id"]]["order"])
        if a.limit:
            recs = recs[: a.limit]
        rows, stopped = [], None
        for r in recs:
            row = {"case_id": r["case_id"], "system": system, "route": r["route"]}
            try:
                row.update(judge_one(llm, cases[r["case_id"]]["customer_text"],
                                     labels[r["case_id"]]["ideal_action"], r["draft"], prompt))
            except DailyLimitReached as e:
                stopped = str(e)
                break
            except LLMError as e:
                row["error"] = str(e)[:300]
            rows.append(row)
        (out_dir / f"judge{('_' + a.tag) if a.tag else ''}_{system}_{a.which}.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
        ok = [x for x in rows if "error" not in x]
        summary[system] = {"judged": len(ok), "of": len(recs), "errors": len(rows) - len(ok),
                           "pass_rate": round(sum(x["overall"] == "pass" for x in ok) / len(ok), 3) if ok else None,
                           "unsupported_claim_rate": round(sum(x["unsupported_claim"] == "yes" for x in ok) / len(ok), 3) if ok else None}
        if stopped:
            print(f"\nSTOPPED during {system}: {stopped}\nEverything so far is cached; run the same command again later.")
            break
    summary["llm"] = {"provider": llm.provider, "model": llm.model, **llm.stats}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
