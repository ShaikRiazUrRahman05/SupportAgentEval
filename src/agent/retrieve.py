"""Retrieval index over TRAINING cases only: find past cases similar to a new message.

Run once:  python -m src.agent.retrieve        (builds data/processed/index/)

- Encoder `minilm` (sentence-transformers, default) or `tfidf` (offline fallback, used in tests).
- The index stores the customer text and the brand's first reply for every training case whose
  reply is complete (partial "1/2" replies are excluded: they are half an answer).
- Search returns the k most similar cases, skipping cases whose brand reply is a near-copy of one
  already returned, so five identical "please DM us" templates don't crowd out real fixes.
"""
from __future__ import annotations

import argparse
import json
import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.preprocessing import normalize


def reply_key(text: str) -> str:
    """Normalised reply used to spot templates: placeholders, names and digits removed."""
    t = re.sub(r"<[A-Z_]+>", " ", text.lower())
    t = re.sub(r"[^a-z ]+", " ", t)
    words = [w for w in t.split() if len(w) > 2]
    return " ".join(words[:12])


@dataclass
class Index:
    encoder: str
    meta: pd.DataFrame          # case_id, customer_text, brand_reply
    vectors: np.ndarray         # L2-normalised rows
    tfidf: object | None = None
    _model: object | None = None

    # ---------- build / load ----------
    @classmethod
    def build(cls, cfg: dict, encoder: str | None = None) -> "Index":
        r = cfg["agent"]["retrieval"]
        enc = encoder or r["encoder"]
        train = pd.read_parquet(Path(cfg["paths"]["processed_dir"]) / "cases_train.parquet")
        if r["exclude_partial_replies"]:
            train = train[~train["brand_reply_is_partial"]]
        meta = train[["case_id", "customer_text", "brand_reply"]].reset_index(drop=True)
        idx = cls(enc, meta, np.zeros((0, 0)))
        idx.vectors = idx._fit_encode(meta["customer_text"].tolist(), cfg)
        return idx

    def _fit_encode(self, texts: list[str], cfg: dict) -> np.ndarray:
        if self.encoder == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.tfidf = TfidfVectorizer(min_df=2, ngram_range=(1, 2), sublinear_tf=True)
            return normalize(self.tfidf.fit_transform(texts))  # sparse matrix
        return self._encode(texts, cfg)

    def _encode(self, texts: list[str], cfg: dict | None = None) -> np.ndarray:
        if self.encoder == "tfidf":
            return normalize(self.tfidf.transform(texts))
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            name = (cfg or {}).get("intents", {}).get("embed", {}).get("model", "sentence-transformers/all-MiniLM-L6-v2")
            self._model = SentenceTransformer(name, device="cpu")
        clean = [re.sub(r"<[A-Z_]+>", " ", t) for t in texts]
        return self._model.encode(clean, batch_size=64, show_progress_bar=len(texts) > 500,
                                  normalize_embeddings=True).astype(np.float32)

    def save(self, out_dir: Path) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        self.meta.to_parquet(out_dir / "meta.parquet", index=False)
        with open(out_dir / "vectors.pkl", "wb") as f:
            pickle.dump({"encoder": self.encoder, "vectors": self.vectors, "tfidf": self.tfidf}, f)
        (out_dir / "index_info.json").write_text(json.dumps({"encoder": self.encoder, "n": len(self.meta)}))

    @classmethod
    def load(cls, out_dir: Path) -> "Index":
        with open(out_dir / "vectors.pkl", "rb") as f:
            d = pickle.load(f)
        return cls(d["encoder"], pd.read_parquet(out_dir / "meta.parquet"), d["vectors"], d["tfidf"])

    # ---------- search ----------
    def search(self, text: str, k: int = 5, candidates: int = 40) -> list[dict]:
        q = self._encode([text])
        sims = q @ self.vectors.T
        sims = np.asarray(sims.todense() if hasattr(sims, "todense") else sims).ravel()
        top = np.argsort(-sims)[:candidates]
        out, seen = [], set()
        for i in top:
            row = self.meta.iloc[int(i)]
            key = reply_key(row["brand_reply"])
            if key in seen:
                continue
            seen.add(key)
            out.append({"case_id": row["case_id"], "similarity": round(float(sims[i]), 4),
                        "customer_text": row["customer_text"], "brand_reply": row["brand_reply"]})
            if len(out) == k:
                break
        return out


def index_path(cfg: dict, encoder: str | None = None) -> Path:
    enc = encoder or cfg["agent"]["retrieval"]["encoder"]
    return Path(cfg["agent"]["retrieval"]["index_dir"]) / enc


def main() -> None:
    import yaml
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--encoder", choices=["minilm", "tfidf"])
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    idx = Index.build(cfg, a.encoder)
    idx.save(index_path(cfg, idx.encoder))
    print(f"index: {len(idx.meta):,} training cases, encoder={idx.encoder}")


if __name__ == "__main__":
    main()
