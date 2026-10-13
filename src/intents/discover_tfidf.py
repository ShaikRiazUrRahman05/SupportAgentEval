"""Intent discovery, method 1: TF-IDF + NMF topic model. Runs offline in seconds.

Run:  python -m src.intents.discover_tfidf

Each case is assigned to its strongest topic. Cases with no topic weight at all
(nothing but stopwords) are marked -1.
"""
from __future__ import annotations

import argparse

import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer

from src.intents.common import STOPWORDS, TOKEN_PATTERN, for_vectorizer, load_cfg, load_sample, save_assignments


def fit_nmf(cfg: dict, texts) -> tuple[TfidfVectorizer, NMF]:
    """Fit the topic model. Deterministic for a given sample and seed; reused by golden sampling."""
    t = cfg["intents"]["tfidf"]
    vec = TfidfVectorizer(
        stop_words=STOPWORDS, token_pattern=TOKEN_PATTERN, ngram_range=(1, 2),
        min_df=t["min_df"], max_df=t["max_df"], sublinear_tf=True, preprocessor=for_vectorizer,
    )
    nmf = NMF(n_components=t["n_topics"], init="nndsvd", random_state=cfg["seed"], max_iter=400)
    nmf.fit(vec.fit_transform(texts))
    return vec, nmf


def run(cfg: dict) -> None:
    sample = load_sample(cfg)
    t = cfg["intents"]["tfidf"]
    vec, nmf = fit_nmf(cfg, sample["customer_text"])
    W = nmf.transform(vec.transform(sample["customer_text"]))
    labels = W.argmax(axis=1)
    strength = W.max(axis=1)
    labels[strength == 0] = -1
    # share of the case's topic weight that sits in its top topic: low = mixed message
    purity = np.divide(strength, W.sum(axis=1), out=np.zeros_like(strength), where=W.sum(axis=1) > 0)
    save_assignments(cfg, "nmf", sample, labels, purity,
                     {"n_topics": t["n_topics"], "vocab_size": len(vec.vocabulary_)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    run(load_cfg(ap.parse_args().config))
