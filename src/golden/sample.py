"""Sample the golden and dev sets from the held-out pool (newest 20% of cases).

Run:  python -m src.golden.sample

Three slices per set, so rare but important cases are measurable:
  stratified  random within each word-topic, proportional to the pool, with a floor per topic
  risk        cases matching an escalation-risk keyword list (money, security, legal, anger)
  hard        very short, mixed-topic, or long-thread cases

Rules:
  - Held-out pool only; training data is never sampled.
  - Cases whose brand reply is a partial "1/2" tweet are excluded: their reference reply is incomplete.
  - Golden and dev are disjoint, and near-duplicates (TF-IDF cosine >= 0.85) are skipped.
  - Each case gets a random `order` so the labeller never sees which slice it came from.
  - Refuses to overwrite a set that already has labels.

Note for the report: the risk keyword list is a sampling device only. The agent's own escalation
rules (Phase 4) must be written independently, and recall is reported separately for the
stratified slice, so that enrichment cannot flatter the headline.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from src.intents.common import load_cfg, load_sample
from src.intents.discover_tfidf import fit_nmf

RISK = re.compile(
    r"\b(?:hack(?:ed)?|fraud|scam|unauthori[sz]ed|stolen|lawyer|sue|court|police|fir|chargeback|"
    r"charged (?:twice|again|me)|double charged|debited|still no refund|not refunded|refund\w* (?:yet|still)|"
    r"locked out|someone (?:used|changed|logged)|third time|3rd time|again and again|never again|"
    r"closing my account|worst|pathetic|useless|cheat\w*|threat\w*|unsafe|walked into)\b",
    re.I,
)
CAPS_WORD = re.compile(r"\b[A-Z]{4,}\b")

FIELDS = ["case_id", "order", "slice", "topic", "weight", "created_at", "customer_text",
          "n_opening_tweets", "thread_n_customer_tweets", "brand_reply"]


def flag_cases(pool: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    g = cfg["golden"]
    vec, nmf = fit_nmf(cfg, load_sample(cfg)["customer_text"])
    W = nmf.transform(vec.transform(pool["customer_text"]))
    s = W.sum(axis=1)
    pool = pool.copy()
    pool["topic"] = np.where(W.max(axis=1) > 0, W.argmax(axis=1), -1)
    pool["purity"] = np.divide(W.max(axis=1), s, out=np.zeros_like(s), where=s > 0)
    caps = pool["customer_text"].map(lambda t: len(CAPS_WORD.findall(t)))
    pool["is_risk"] = pool["customer_text"].str.contains(RISK) | (caps >= 3)
    pool["is_hard"] = (
        (pool["customer_tokens"] <= g["hard_max_tokens"])
        | (pool["purity"] < g["hard_max_purity"])
        | (pool["thread_n_customer_tweets"] >= g["hard_min_customer_tweets"])
    )
    return pool


def allocate(counts: pd.Series, n: int, floor: int) -> pd.Series:
    """Proportional allocation with a floor per stratum (largest remainder)."""
    base = pd.Series(np.minimum(floor, counts.values), index=counts.index)
    rest = n - base.sum()
    share = (counts - base).clip(lower=0)
    raw = share / share.sum() * rest
    alloc = base + np.floor(raw).astype(int)
    left = n - alloc.sum()
    for t in (raw - np.floor(raw)).sort_values(ascending=False).index[:left]:
        alloc[t] += 1
    return np.minimum(alloc, counts)


class Picker:
    """Draws cases while skipping near-duplicates of anything already picked (in either set)."""

    def __init__(self, pool: pd.DataFrame, threshold: float):
        self.vecs = normalize(TfidfVectorizer(min_df=2, sublinear_tf=True).fit_transform(pool["customer_text"]))
        self.pos = {cid: i for i, cid in enumerate(pool["case_id"])}
        self.threshold = threshold
        self.taken: list[int] = []
        self.skipped_dupes = 0

    def try_take(self, case_id: str) -> bool:
        i = self.pos[case_id]
        if self.taken:
            sims = (self.vecs[self.taken] @ self.vecs[i].T).toarray().ravel()
            if sims.max() >= self.threshold:
                self.skipped_dupes += 1
                return False
        self.taken.append(i)
        return True

    def draw(self, candidates: pd.DataFrame, n: int, rng: np.random.Generator) -> list[str]:
        out = []
        for cid in candidates["case_id"].to_numpy()[rng.permutation(len(candidates))]:
            if len(out) == n:
                break
            if self.pos[cid] not in self.taken and self.try_take(cid):
                out.append(cid)
        return out


def build_set(pool: pd.DataFrame, spec: dict, picker: Picker, cfg: dict, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    chosen: dict[str, str] = {}
    weights: dict[str, float] = {}

    counts = pool["topic"].value_counts().sort_index()
    alloc = allocate(counts, spec["stratified"], cfg["golden"]["min_per_topic"])
    for topic, n in alloc.items():
        got = picker.draw(pool[(pool["topic"] == topic) & ~pool["case_id"].isin(chosen)], int(n), rng)
        for cid in got:
            chosen[cid] = "stratified"
            weights[cid] = counts[topic] / max(len(got), 1)  # pool cases each sampled case stands for

    for name, flag in [("risk", "is_risk"), ("hard", "is_hard")]:
        cand = pool[pool[flag] & ~pool["case_id"].isin(chosen)]
        for cid in picker.draw(cand, spec[name], rng):
            chosen[cid] = name

    out = pool[pool["case_id"].isin(chosen)].copy()
    out["slice"] = out["case_id"].map(chosen)
    out["weight"] = out["case_id"].map(weights)  # only stratified cases carry a weight
    out["order"] = rng.permutation(len(out)) + 1
    return out.sort_values("order")


def write_jsonl(df: pd.DataFrame, path: Path) -> None:
    with open(path, "w") as f:
        for r in df[FIELDS].to_dict("records"):
            r["created_at"] = str(r["created_at"])
            r["weight"] = None if pd.isna(r["weight"]) else round(float(r["weight"]), 3)
            r["topic"] = int(r["topic"])
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def run(cfg: dict, force: bool = False) -> dict:
    g = cfg["golden"]
    out_dir = Path(g["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    v = g["version"]
    for name in ("golden", "dev"):
        labels = out_dir / f"{name}_v{v}_labels.jsonl"
        if labels.exists() and labels.stat().st_size > 0 and not force:
            raise SystemExit(f"{labels} already has labels; refusing to resample. Bump golden.version instead.")

    held = pd.read_parquet(Path(cfg["paths"]["processed_dir"]) / "cases_heldout.parquet")
    pool = held[~held["brand_reply_is_partial"]].reset_index(drop=True)
    pool = flag_cases(pool, cfg)
    picker = Picker(pool, g["near_duplicate_cosine"])

    summary = {"pool_size": len(pool), "pool_risk": int(pool["is_risk"].sum()), "pool_hard": int(pool["is_hard"].sum())}
    for name in ("golden", "dev"):  # golden first, so dev can never take a golden case
        spec = g[name]
        s = build_set(pool, spec, picker, cfg, cfg["seed"] + spec["seed_offset"])
        write_jsonl(s, out_dir / f"{name}_v{v}_cases.jsonl")
        summary[name] = {"n": len(s), **s["slice"].value_counts().to_dict(),
                         "topics_covered": int(s["topic"].nunique())}
    summary["near_duplicates_skipped"] = picker.skipped_dupes
    (out_dir / f"sampling_v{v}.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--force", action="store_true", help="resample even if labels exist (never for a labelled set)")
    a = ap.parse_args()
    run(load_cfg(a.config), a.force)
