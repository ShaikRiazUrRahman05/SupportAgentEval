"""Phase 1 pipeline: brand extract -> cleaned, masked, split cases.

Run:  python -m src.data.build --config configs/default.yaml

Outputs (data/processed/):
  cases_train.parquet       oldest 80% of usable cases: retrieval index + training data
  cases_heldout.parquet     newest 20%: the pool the golden and dev sets are sampled from
  cases_unanswered.parquet  customer openings the brand never replied to (analysis only)
  cases_dropped.parquet     everything filtered out, with drop_reason
  stats.json                every count in the funnel, used by docs/data_report.md
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

import pandas as pd
import yaml

from src.data.clean import clean_brand_reply, clean_text, n_tokens
from src.data.pii import mask_pii
from src.data.threads import build_raw_cases, load_tweets

# Rough "redirect only" detector for the data report. Not used by the agent.
REDIRECT = re.compile(
    r"\b(?:DM|direct message|reach out|contact us|live chat|via chat|by phone|call us|"
    r"e-?mail|link provided|fill (?:in|out)|<URL>)\b",
    re.I,
)
ACTION = re.compile(
    r"\b(?:try|restart|reinstall|update|clear|go to|settings|sign out|log out|tap|select|"
    r"press|hold|turn off|reset|your orders|tracking|refund (?:has|will|was)|deliver(?:y|ed) by)\b",
    re.I,
)


def resolve_raw_path(path: str) -> str:
    for p in (path, path + ".gz"):
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"Brand extract not found at {path} or {path}.gz. Run scripts/extract_brand.py first.")


def detect_language(texts: pd.Series) -> pd.DataFrame:
    from fast_langdetect import detect  # imported here so tests don't need the model

    langs, scores = [], []
    for t in texts:
        t = re.sub(r"<[A-Z_]+>", " ", t).replace("\n", " ").strip()
        if not t:
            langs.append("und"), scores.append(0.0)
            continue
        r = detect(t, model="lite")[0]
        langs.append(r["lang"]), scores.append(float(r["score"]))
    return pd.DataFrame({"lang": langs, "lang_score": scores}, index=texts.index)


def normalise_for_dedupe(text: str) -> str:
    t = re.sub(r"<[A-Z_]+>", " ", text.lower())
    return re.sub(r"[^a-z]+", " ", t).strip()


def run(cfg: dict) -> dict:
    brand = cfg["brand"]
    out_dir = Path(cfg["paths"]["processed_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    stats: dict = {"brand": brand}

    raw_path = resolve_raw_path(cfg["paths"]["raw_brand_csv"])
    tweets = load_tweets(raw_path)
    stats["tweets_total"] = len(tweets)
    stats["tweets_brand"] = int((tweets["author_id"] == brand).sum())
    stats["tweets_customer"] = int(tweets["inbound"].sum())
    print(f"loaded {len(tweets):,} tweets from {raw_path}")

    c = cfg["cases"]
    cases = build_raw_cases(tweets, brand, c["max_opening_tweets"])
    stats["threads_customer_initiated"] = len(cases)
    stats["threads_answered"] = int(cases["answered"].sum())
    print(f"built {len(cases):,} customer-initiated threads ({stats['threads_answered']:,} answered)")

    # Clean + mask customer text
    cust = cases["customer_text_raw"].map(clean_text).map(mask_pii)
    cases["customer_text"] = cust.map(lambda x: x[0])
    cases["customer_pii"] = cust.map(lambda x: json.dumps(x[1]))

    # Clean + mask brand reply, keep sign-off initials only as a has/hasn't flag
    rep = cases["brand_reply_raw"].map(clean_brand_reply)
    masked = rep.map(lambda x: mask_pii(x[0]))
    cases["brand_reply"] = masked.map(lambda x: x[0])
    cases["brand_has_signoff"] = rep.map(lambda x: x[1] is not None)
    cases["brand_reply_is_partial"] = rep.map(lambda x: x[2])

    cases["customer_tokens"] = cases["customer_text"].map(n_tokens)
    lang = detect_language(cases["customer_text"])
    cases = cases.join(lang)

    # Drop reasons, first match wins, in this order
    keep_lang, min_score = cfg["language"]["keep"], cfg["language"]["min_score"]
    reason = pd.Series("", index=cases.index)
    not_lang = (cases["lang"] != keep_lang) | (cases["lang_score"] < min_score)
    reason[not_lang] = "non_english"
    reason[(reason == "") & (cases["customer_tokens"] < c["min_customer_tokens"])] = "too_short"
    cases["drop_reason"] = reason

    unanswered = cases[(reason == "") & ~cases["answered"]]
    usable = cases[(reason == "") & cases["answered"]].copy()
    dropped = cases[reason != ""]

    # Time split on the opening tweet's timestamp
    usable = usable.sort_values("created_at").reset_index(drop=True)
    cut = int(len(usable) * cfg["split"]["train_fraction"])
    cutoff_time = usable.loc[cut, "created_at"]
    usable["split"] = ["train"] * cut + ["heldout"] * (len(usable) - cut)

    # Exact duplicates across the boundary would leak: drop them from held-out
    usable["dedupe_key"] = usable["customer_text"].map(normalise_for_dedupe)
    train_keys = set(usable.loc[usable["split"] == "train", "dedupe_key"])
    leak = (usable["split"] == "heldout") & usable["dedupe_key"].isin(train_keys) & (usable["dedupe_key"] != "")
    leaked = usable[leak].assign(drop_reason="duplicate_of_train")
    usable = usable[~leak]
    dropped = pd.concat([dropped, leaked])

    train = usable[usable["split"] == "train"]
    heldout = usable[usable["split"] == "heldout"]

    cols_drop = ["dedupe_key"]
    for name, frame in [("train", train), ("heldout", heldout), ("unanswered", unanswered), ("dropped", dropped)]:
        frame.drop(columns=[x for x in cols_drop if x in frame], errors="ignore").to_parquet(
            out_dir / f"cases_{name}.parquet", index=False
        )

    # ---- stats for the data report ----
    redirect = usable["brand_reply"].str.contains(REDIRECT) & ~usable["brand_reply"].str.contains(ACTION)
    stats.update(
        {
            "dropped_too_short": int((dropped["drop_reason"] == "too_short").sum()),
            "dropped_non_english": int((dropped["drop_reason"] == "non_english").sum()),
            "dropped_duplicate_of_train": int(len(leaked)),
            "unanswered_english": len(unanswered),
            "usable_cases": len(usable),
            "train_cases": len(train),
            "heldout_cases": len(heldout),
            "split_cutoff_utc": str(cutoff_time),
            "train_date_range": [str(train["created_at"].min()), str(train["created_at"].max())],
            "heldout_date_range": [str(heldout["created_at"].min()), str(heldout["created_at"].max())],
            "top_dropped_languages": dropped.loc[dropped["drop_reason"] == "non_english", "lang"]
            .value_counts().head(8).to_dict(),
            "opening_tweets_distribution": usable["n_opening_tweets"].value_counts().sort_index().to_dict(),
            "partial_brand_replies": int(usable["brand_reply_is_partial"].sum()),
            "reply_delay_min_median": round(float(usable["reply_delay_min"].median()), 1),
            "thread_tweets_median": float(usable["thread_n_tweets"].median()),
            "threads_with_3plus_customer_tweets": int((usable["thread_n_customer_tweets"] >= 3).sum()),
            "brand_reply_has_signoff_pct": round(100 * usable["brand_has_signoff"].mean(), 1),
            "brand_reply_redirect_only_pct_approx": round(100 * redirect.mean(), 1),
            "customer_tokens_median": float(usable["customer_tokens"].median()),
            "pii_masked_in_customer_text": _sum_counts(usable["customer_pii"]),
        }
    )
    stats = json.loads(json.dumps(stats, default=str))
    (out_dir / "stats.json").write_text(json.dumps(stats, indent=2))
    write_report(stats, train, heldout, Path(cfg["paths"]["data_report"]), cfg["seed"])
    print(json.dumps({k: stats[k] for k in ["usable_cases", "train_cases", "heldout_cases"]}))
    return stats


def _sum_counts(series: pd.Series) -> dict[str, int]:
    total: dict[str, int] = {}
    for d in series:
        for k, v in json.loads(d).items():
            total[k] = total.get(k, 0) + v
    return total


def write_report(stats: dict, train: pd.DataFrame, heldout: pd.DataFrame, path: Path, seed: int) -> None:
    """Generated file: every number comes from stats.json. Do not edit by hand."""
    s = stats
    ex = heldout.sample(8, random_state=seed)
    lines = [
        f"# Data report: @{s['brand']}",
        "",
        "_Generated by `make data` from `data/processed/stats.json`. Do not edit by hand._",
        "",
        "## Funnel",
        "",
        "| Stage | Count |",
        "| --- | ---: |",
        f"| Tweets in brand extract | {s['tweets_total']:,} |",
        f"| Customer-initiated threads addressed to the brand | {s['threads_customer_initiated']:,} |",
        f"| … answered by the brand | {s['threads_answered']:,} |",
        f"| Dropped: not English | {s['dropped_non_english']:,} |",
        f"| Dropped: opening message under 3 words | {s['dropped_too_short']:,} |",
        f"| Dropped: held-out duplicate of a training message | {s['dropped_duplicate_of_train']:,} |",
        f"| English openings never answered (kept for analysis) | {s['unanswered_english']:,} |",
        f"| **Usable cases** | **{s['usable_cases']:,}** |",
        f"| Train (oldest 80%) | {s['train_cases']:,} |",
        f"| Held-out pool (newest 20%) | {s['heldout_cases']:,} |",
        "",
        f"Split cutoff: {s['split_cutoff_utc']} UTC. Held-out range: {s['heldout_date_range'][0][:10]} to {s['heldout_date_range'][1][:10]}.",
        "",
        "## Shape of the data",
        "",
        f"- Median opening message: {s['customer_tokens_median']:.0f} words; opening tweets merged per case: {s['opening_tweets_distribution']}.",
        f"- Median brand reply delay: {s['reply_delay_min_median']} minutes.",
        f"- Median thread length: {s['thread_tweets_median']:.0f} tweets; threads where the customer tweeted 3+ times: {s['threads_with_3plus_customer_tweets']:,}.",
        f"- Brand first replies that are one part of a split reply (\"1/2\"), flagged, not merged: {s['partial_brand_replies']:,}.",
        f"- Brand replies with agent initials sign-off: {s['brand_reply_has_signoff_pct']}%.",
        f"- Brand first replies that only redirect (DM, chat, email, link) with no concrete step, approximate keyword measure: {s['brand_reply_redirect_only_pct_approx']}%.",
        f"- Non-English openings dropped, by language: {s['top_dropped_languages']}.",
        f"- Personal data masked in customer text: {s['pii_masked_in_customer_text']}.",
        "",
        "## Random held-out examples (masked)",
        "",
        "| Customer opening | Brand first reply |",
        "| --- | --- |",
    ]
    for _, r in ex.iterrows():
        a = r["customer_text"].replace("|", "/")[:220]
        b = r["brand_reply"].replace("|", "/")[:220]
        lines.append(f"| {a} | {b} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    args = ap.parse_args()
    cfg = yaml.safe_load(open(args.config))
    run(cfg)


if __name__ == "__main__":
    main()
