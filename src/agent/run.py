"""Run a system over the dev or golden set and save one record per case.

  python -m src.agent.run --system agent --set dev
  python -m src.agent.run --system b2 --set dev
  python -m src.agent.run --system b0 --set golden --final
  python -m src.agent.run --system agent --set dev --provider mock     # offline test, never reported

Outputs: data/outputs/<system>_<set>.jsonl and <system>_<set>_summary.json.
Golden runs need --final: the golden set is only touched once tuning on dev is finished.
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import yaml

from src.agent.pipeline import run_llm_system
from src.agent.retrieve import Index, index_path
from src.golden.store import read_jsonl
from src.llm.client import DailyLimitReached, LLMClient

SYSTEMS = ["agent", "b2", "b1", "b0", "b0_always"]


def load_index(cfg: dict, encoder: str | None) -> Index:
    p = index_path(cfg, encoder)
    if not (p / "vectors.pkl").exists():
        raise SystemExit(f"No retrieval index at {p}. Run: python -m src.agent.retrieve"
                         + (f" --encoder {encoder}" if encoder else ""))
    return Index.load(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--system", choices=SYSTEMS, required=True)
    ap.add_argument("--set", dest="which", choices=["dev", "golden"], required=True)
    ap.add_argument("--provider", choices=["groq", "anthropic", "ollama", "mock"])
    ap.add_argument("--encoder", choices=["minilm", "tfidf"], help="retrieval index to use (agent)")
    ap.add_argument("--offline", action="store_true", help="use cached LLM answers only; fail on a miss")
    ap.add_argument("--limit", type=int, help="first N cases only (smoke test)")
    ap.add_argument("--final", action="store_true", help="required for golden: tuning on dev is finished")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    if a.which == "golden" and not a.final:
        raise SystemExit("Golden runs need --final. Tune on dev first; the golden set is touched once.")

    g = cfg["golden"]
    cases = sorted(read_jsonl(Path(g["out_dir"]) / f"{a.which}_v{g['version']}_cases.jsonl"), key=lambda c: c["order"])
    if a.limit:
        cases = cases[: a.limit]

    llm = None
    if a.system in ("agent", "b2"):
        llm = LLMClient.from_config(cfg, a.provider, a.offline)
        index = load_index(cfg, a.encoder) if a.system == "agent" else None
        runner = lambda c: run_llm_system(c, llm, cfg, index, a.system)  # noqa: E731
        tag = f"{a.system}" + ("_mock" if llm.provider == "mock" else "")
    else:
        from src.baselines.simple import B0, B1
        tfidf = load_index(cfg, "tfidf")
        model = B1(cfg, tfidf) if a.system == "b1" else B0(cfg, tfidf, always_escalate=a.system == "b0_always")
        runner = model.run
        tag = a.system

    out_dir = Path(cfg["agent"]["outputs_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{tag}_{a.which}.jsonl"
    t0 = time.time()
    records = []
    stopped = None
    with open(out, "w") as f:
        for i, c in enumerate(cases, 1):
            try:
                rec = runner(c)
            except DailyLimitReached as e:
                stopped = str(e)
                break
            records.append(rec)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if i % 10 == 0 or i == len(cases):
                print(f"  {i}/{len(cases)} cases", flush=True)
    if stopped:
        print(f"\nSTOPPED after {len(records)}/{len(cases)} cases: {stopped}\n"
              "Everything so far is cached. Run the same command again tomorrow to continue.")

    summary = {
        "system": tag, "set": a.which, "n": len(records), "complete": stopped is None and len(records) == len(cases),
        "seconds": round(time.time() - t0, 1),
        "routes": dict(Counter(r["route"] for r in records)),
        "reasons": dict(Counter(r["reason_code"] for r in records)),
        "cases_with_errors": sum(bool(r["errors"]) for r in records),
        "drafts_failing_checks": sum(r["checks_passed"] is False for r in records),
        "llm": {"provider": llm.provider, "model": llm.model, **llm.stats} if llm else None,
    }
    (out_dir / f"{tag}_{a.which}_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
