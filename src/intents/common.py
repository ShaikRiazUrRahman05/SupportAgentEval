"""Shared pieces for intent discovery: the fixed sample, stopwords, cluster terms, I/O.

Every discovery method (TF-IDF/NMF, embeddings + HDBSCAN, embeddings + KMeans)
runs on the SAME sample of training cases, so their groupings can be compared
case by case.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

# Words that appear in almost every message to this brand and carry no intent.
DOMAIN_STOPWORDS = {
    "amazon", "amazonhelp", "amazonuk", "amazonin", "help", "hi", "hello", "hey", "thanks", "thank",
    "pls", "plz", "please", "just", "got", "get", "im", "ive", "dont", "u", "ur", "guys", "really",
    "know", "want", "need", "like", "say", "says", "said", "did", "does", "doesnt", "didnt", "cant",
    "url", "user", "order_id", "number", "phone", "email", "card", "today", "yesterday", "day", "days",
}
STOPWORDS = sorted(ENGLISH_STOP_WORDS | DOMAIN_STOPWORDS)
TOKEN_PATTERN = r"(?u)\b[a-zA-Z][a-zA-Z']{1,}\b"


def load_cfg(path: str = "configs/default.yaml") -> dict:
    return yaml.safe_load(open(path))


def for_vectorizer(text: str) -> str:
    """Drop placeholders like <URL>, lower-case, drop apostrophes so "don't" -> "dont"."""
    return re.sub(r"<[A-Z_]+>", " ", text).lower().replace("'", "").replace("’", "")


def make_sample(cfg: dict) -> pd.DataFrame:
    """Fixed, seeded sample of training cases, written once and reused by every method."""
    ic = cfg["intents"]
    path = Path(ic["sample_file"])
    train = pd.read_parquet(Path(cfg["paths"]["processed_dir"]) / "cases_train.parquet")
    if ic.get("exclude_partial_replies"):
        train = train[~train["brand_reply_is_partial"]]
    sample = (
        train.sample(n=min(ic["sample_size"], len(train)), random_state=cfg["seed"])
        .sort_values("case_id")[["case_id", "created_at", "customer_text", "brand_reply"]]
        .reset_index(drop=True)
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    sample.to_parquet(path, index=False)
    return sample


def load_sample(cfg: dict) -> pd.DataFrame:
    path = Path(cfg["intents"]["sample_file"])
    return pd.read_parquet(path) if path.exists() else make_sample(cfg)


def cluster_terms(texts: pd.Series, labels: np.ndarray, top_n: int = 10) -> dict[int, list[str]]:
    """Class-based TF-IDF (c-TF-IDF, Grootendorst 2022): the words that set each cluster apart."""
    cv = CountVectorizer(
        stop_words=STOPWORDS, token_pattern=TOKEN_PATTERN, ngram_range=(1, 2), min_df=3,
        preprocessor=for_vectorizer,
    )
    X = cv.fit_transform(texts)
    vocab = np.array(cv.get_feature_names_out())
    clusters = sorted(set(labels.tolist()) - {-1})
    tf = np.vstack([np.asarray(X[labels == c].sum(axis=0)).ravel() for c in clusters]).astype(float)
    tf = tf / np.maximum(tf.sum(axis=1, keepdims=True), 1)
    freq = np.asarray(X.sum(axis=0)).ravel()
    idf = np.log(1 + (np.asarray([X[labels == c].sum() for c in clusters]).mean()) / np.maximum(freq, 1))
    ctfidf = tf * idf
    return {c: vocab[np.argsort(-ctfidf[i])[:top_n]].tolist() for i, c in enumerate(clusters)}


def save_assignments(cfg: dict, method: str, sample: pd.DataFrame, labels: np.ndarray,
                     scores: np.ndarray | None, meta: dict) -> None:
    out = Path(cfg["intents"]["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame({"case_id": sample["case_id"], "cluster": labels.astype(int)})
    if scores is not None:
        df["score"] = scores
    df.to_parquet(out / f"{method}.parquet", index=False)
    terms = cluster_terms(sample["customer_text"], labels)
    summary = {
        "method": method,
        **meta,
        "n_cases": len(df),
        "n_noise": int((labels == -1).sum()),
        "clusters": {
            str(c): {"size": int((labels == c).sum()), "terms": terms[c]} for c in sorted(terms)
        },
    }
    (out / f"{method}_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"{method}: {len(terms)} clusters, {summary['n_noise']} unassigned -> {out}/{method}.parquet")
