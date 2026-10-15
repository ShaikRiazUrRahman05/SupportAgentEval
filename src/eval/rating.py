"""Blind human ratings of drafts, used to validate the LLM judge.

The sample is drawn once from the golden outputs (configs/default.yaml: judge.rating_sample), shuffled, and
saved WITHOUT system names in the order you see them; the mapping back to systems lives in a separate file
the app never reads. Ratings are stored append-only, latest per item wins (same as labels).
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from src.golden.store import latest_labels, read_jsonl

QUESTIONS = {
    "does_action": ["yes", "partial", "no"],
    "unsupported_claim": ["no", "yes"],
    "tone_ok": ["yes", "no"],
}


def rating_paths(cfg: dict) -> dict:
    d = Path(cfg["golden"]["out_dir"])
    v = cfg["golden"]["version"]
    return {"items": d / f"rating_v{v}_items.jsonl", "key": d / f"rating_v{v}_key.jsonl",
            "ratings": d / f"rating_v{v}_ratings.jsonl"}


def build_sample(cfg: dict, which: str = "golden") -> int:
    """Draw the blind sample. Refuses to redraw once ratings exist, so the sample can't be cherry-picked."""
    p = rating_paths(cfg)
    if p["ratings"].exists() and p["ratings"].stat().st_size:
        raise SystemExit("Ratings already exist; the sample is fixed. Delete them only if you mean to start over.")
    g = cfg["golden"]
    d = Path(g["out_dir"])
    cases = {c["case_id"]: c for c in read_jsonl(d / f"{which}_v{g['version']}_cases.jsonl")}
    labels = latest_labels(d / f"{which}_v{g['version']}_labels.jsonl")
    out_dir = Path(cfg["agent"]["outputs_dir"])
    rnd = random.Random(cfg["judge"]["seed"])
    picked, used_cases = [], set()
    for system, n in cfg["judge"]["rating_sample"].items():
        src = out_dir / f"{system}_{which}.jsonl"
        if not src.exists():
            raise SystemExit(f"No outputs for {system} on {which} yet ({src}). Run the systems first.")
        pool = [r for r in read_jsonl(src) if r["case_id"] in labels and r.get("draft")
                and r["case_id"] not in used_cases]          # one draft per case: no side-by-side comparisons
        pool.sort(key=lambda r: r["case_id"])
        for r in rnd.sample(pool, min(n, len(pool))):
            used_cases.add(r["case_id"])
            picked.append((system, r))
    rnd.shuffle(picked)
    items, key = [], []
    for i, (system, r) in enumerate(picked, 1):
        c = cases[r["case_id"]]
        items.append({"item": i, "case_id": r["case_id"], "customer_text": c["customer_text"],
                      "ideal_action": labels[r["case_id"]]["ideal_action"], "draft": r["draft"]})
        key.append({"item": i, "case_id": r["case_id"], "system": system})
    for path, rows in ((p["items"], items), (p["key"], key)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
    return len(items)


def latest_ratings(path: Path) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for r in read_jsonl(path):
        out[r["item"]] = r
    return out


def save_rating(path: Path, item: int, answers: dict, note: str | None = None) -> dict:
    bad = [k for k, opts in QUESTIONS.items() if answers.get(k) not in opts]
    if bad:
        raise ValueError(f"answer every question: {bad}")
    rec = {"item": item, **{k: answers[k] for k in QUESTIONS}, "note": note or None,
           "overall": ("pass" if answers["does_action"] in ("yes", "partial") and answers["unsupported_claim"] == "no"
                       and answers["tone_ok"] == "yes" else "fail"),
           "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    import argparse

    import yaml
    ap = argparse.ArgumentParser(description="Draw the blind rating sample from the golden outputs.")
    ap.add_argument("--config", default="configs/default.yaml")
    a = ap.parse_args()
    n = build_sample(yaml.safe_load(open(a.config)))
    print(f"{n} drafts sampled for blind rating. Next: make rate")
