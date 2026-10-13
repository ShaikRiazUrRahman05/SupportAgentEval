"""Intent discovery, methods 2 and 3: sentence embeddings, then HDBSCAN and KMeans.

Run on your Mac (downloads the ~90 MB MiniLM model the first time):
    python -m src.intents.discover_embed

Same sample as the TF-IDF method, so results can be compared case by case.
  - HDBSCAN (after UMAP to 10 dimensions) finds dense groups and leaves outliers as -1.
    This is the BERTopic recipe (Grootendorst, 2022), using scikit-learn's HDBSCAN.
  - KMeans on the full embeddings gives a complete partition with the same number of
    groups as NMF, for a like-for-like comparison.

`--encoder lsa` swaps MiniLM for TF-IDF + SVD vectors. It exists only so the code
path can be tested without downloading a model; its results are not used.
"""
from __future__ import annotations

import argparse

import numpy as np
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.preprocessing import normalize

from src.intents.common import load_cfg, load_sample, save_assignments


def encode(texts: list[str], encoder: str, cfg: dict) -> np.ndarray:
    if encoder == "minilm":
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(cfg["intents"]["embed"]["model"], device="cpu")
        return model.encode(texts, batch_size=64, show_progress_bar=True, normalize_embeddings=True)
    if encoder == "lsa":
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer

        X = TfidfVectorizer(min_df=3, sublinear_tf=True).fit_transform(texts)
        return normalize(TruncatedSVD(128, random_state=cfg["seed"]).fit_transform(X))
    raise ValueError(f"unknown encoder {encoder}")


def run(cfg: dict, encoder: str) -> None:
    import umap

    sample = load_sample(cfg)
    e = cfg["intents"]["embed"]
    seed = cfg["seed"]
    texts = [t.replace("<", " ").replace(">", " ") for t in sample["customer_text"]]
    emb = encode(texts, encoder, cfg)
    suffix = "" if encoder == "minilm" else f"_{encoder}"

    km = KMeans(n_clusters=e["kmeans_k"], n_init=10, random_state=seed).fit(emb)
    dist = km.transform(emb).min(axis=1)
    save_assignments(cfg, f"kmeans{suffix}", sample, km.labels_, -dist,
                     {"encoder": encoder, "k": e["kmeans_k"]})

    reduced = umap.UMAP(
        n_neighbors=e["umap_neighbors"], n_components=e["umap_components"],
        min_dist=0.0, metric="cosine", random_state=seed,
    ).fit_transform(emb)
    hdb = HDBSCAN(min_cluster_size=e["hdbscan_min_cluster_size"], min_samples=10).fit(reduced)
    save_assignments(cfg, f"hdbscan{suffix}", sample, hdb.labels_, hdb.probabilities_,
                     {"encoder": encoder, "min_cluster_size": e["hdbscan_min_cluster_size"]})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--encoder", choices=["minilm", "lsa"], default="minilm")
    a = ap.parse_args()
    run(load_cfg(a.config), a.encoder)
