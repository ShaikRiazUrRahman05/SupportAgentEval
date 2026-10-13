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


def run(cfg: dict) -> None:
    sample = load_sample(cfg)
    t = cfg["intents"]["tfidf"]
    vec = TfidfVectorizer(
        stop_words=STOPWORDS, token_pattern=TOKEN_PATTERN, ngram_range=(1, 2),
        min_df=t["min_df"], max_df=t["max_df"], sublinear_tf=True, preprocessor=for_vectorizer,
    )
    X = vec.fit_transform(sample["customer_text"])
    nmf = NMF(n_components=t["n_topics"], init="nndsvd", random_state=cfg["seed"], max_iter=400)
    W = nmf.fit_transform(X)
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
