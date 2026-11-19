"""Fix the judge without fitting it to its own test.

Your 60 blind ratings are split ONCE, at random, into a calibration part and a test part:
  - calibration: the only drafts used to see where the judge goes wrong and to rewrite its prompt
  - test:        never looked at while rewriting; agreement of the new judge is reported on these only

Run:
  python -m src.eval.judge_calibration split    # creates data/golden/rating_v1_split.json (once; never redrawn)
  python -m src.eval.judge_calibration show     # prints the CALIBRATION drafts: your answers vs. the v1 judge's
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import yaml

from src.eval.rating import latest_ratings, rating_paths
from src.golden.store import read_jsonl

N_CALIBRATION = 20


def split_path(cfg: dict) -> Path:
    return Path(cfg["golden"]["out_dir"]) / f"rating_v{cfg['golden']['version']}_split.json"


def make_split(cfg: dict) -> dict:
    path = split_path(cfg)
    if path.exists():
        return json.loads(path.read_text())
    items = sorted(latest_ratings(rating_paths(cfg)["ratings"]))
    rnd = random.Random(cfg["judge"]["seed"] + 1)
    calib = sorted(rnd.sample(items, min(N_CALIBRATION, len(items))))
    split = {"calibration": calib, "test": [i for i in items if i not in calib]}
    path.write_text(json.dumps(split, indent=2))
    return split


def load_split(cfg: dict) -> dict:
    path = split_path(cfg)
    if not path.exists():
        raise SystemExit("No split yet. Run: python -m src.eval.judge_calibration split")
    return json.loads(path.read_text())


def show(cfg: dict, tag: str = "") -> None:
    split = load_split(cfg)
    p = rating_paths(cfg)
    items = {r["item"]: r for r in read_jsonl(p["items"])}
    key = {r["item"]: r for r in read_jsonl(p["key"])}
    human = latest_ratings(p["ratings"])
    out_dir = Path(cfg["agent"]["outputs_dir"])
    prefix = f"judge{('_' + tag) if tag else ''}"
    judged = {}
    for system in {k["system"] for k in key.values()}:
        for r in read_jsonl(out_dir / f"{prefix}_{system}_golden.jsonl"):
            judged[(system, r["case_id"])] = r
    n_dis = 0
    for i in split["calibration"]:
        h, k, it = human[i], key[i], items[i]
        j = judged.get((k["system"], k["case_id"]), {})
        disagree = j and any(h[q] != j.get(q) for q in ("does_action", "unsupported_claim", "tone_ok"))
        n_dis += bool(disagree)
        print("=" * 90)
        print(f"item {i}  {'DISAGREE' if disagree else ('agree' if j else 'not judged yet')}")
        print(f"TWEET:  {it['customer_text']}")
        print(f"IDEAL:  {it['ideal_action']}")
        print(f"DRAFT:  {it['draft']}")
        print(f"YOU:    action={h['does_action']:8} claim={h['unsupported_claim']:4} tone={h['tone_ok']:4} -> {h['overall']}")
        if j:
            print(f"JUDGE:  action={j.get('does_action', '?'):8} claim={j.get('unsupported_claim', '?'):4} "
                  f"tone={j.get('tone_ok', '?'):4} -> {j.get('overall', '?')}   ({j.get('reason', j.get('error', ''))})")
    print("=" * 90)
    print(f"{len(split['calibration'])} calibration drafts, {n_dis} disagreements. "
          f"The {len(split['test'])} test drafts are not shown.")


if __name__ == "__main__":
    cfg = yaml.safe_load(open("configs/default.yaml"))
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "split":
        s = make_split(cfg)
        print(f"Split fixed: {len(s['calibration'])} calibration, {len(s['test'])} test drafts.")
    elif cmd == "show":
        show(cfg, sys.argv[2] if len(sys.argv) > 2 else "")
    else:
        raise SystemExit("usage: python -m src.eval.judge_calibration split|show [tag]")
