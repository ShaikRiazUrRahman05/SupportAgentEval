"""Non-LLM baselines. Same record shape as the agent (see src/agent/pipeline.py).

B0 trivial        majority intent, the brand's single most common reply, never escalates
B0-always         same, but escalates everything (shows that perfect recall is cheap without automation)
B1 simple         TF-IDF + logistic regression intent classifier trained on YOUR DEV LABELS,
                  reply = the brand reply of the nearest training case (TF-IDF), escalation = layer-1 rules only.
                  Trained on dev, so B1 is only ever scored on the golden set.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from src.agent.pipeline import _base, finalise
from src.agent.retrieve import Index, reply_key
from src.agent.rules import rule_reason
from src.golden.store import latest_labels


def dev_labels(cfg: dict) -> pd.DataFrame:
    g = cfg["golden"]
    labels = latest_labels(Path(g["out_dir"]) / f"dev_v{g['version']}_labels.jsonl")
    cases = {json.loads(l)["case_id"]: json.loads(l)["customer_text"]
             for l in open(Path(g["out_dir"]) / f"dev_v{g['version']}_cases.jsonl")}
    rows = [{"text": cases[c], "intent": r["intent"]} for c, r in labels.items() if c in cases]
    return pd.DataFrame(rows)


def most_common_reply(index: Index) -> str:
    keys = index.meta["brand_reply"].map(reply_key)
    top = Counter(keys).most_common(1)[0][0]
    return index.meta.loc[keys == top, "brand_reply"].iloc[0]


class B0:
    def __init__(self, cfg: dict, index: Index, always_escalate: bool = False):
        d = dev_labels(cfg)
        self.intent = d["intent"].mode().iloc[0] if len(d) else "delivery_late_or_missing"
        self.reply = most_common_reply(index)
        self.always = always_escalate
        self.cfg = cfg
        self.name = "b0_always" if always_escalate else "b0"

    def run(self, case: dict) -> dict:
        rec = _base(case, self.name)
        rec.update(intent=self.intent, draft=self.reply, checks_passed=True,
                   route="escalate" if self.always else "auto",
                   reason_code="always" if self.always else "none")
        return finalise(rec, self.cfg)


class B1:
    name = "b1"

    def __init__(self, cfg: dict, index: Index):
        d = dev_labels(cfg)
        if len(d) < 20 or d["intent"].nunique() < 2:
            raise SystemExit("B1 needs at least 20 dev labels across 2+ intents; finish dev labelling first.")
        self.clf = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1),
                                 LogisticRegression(max_iter=2000, class_weight="balanced"))
        self.clf.fit(d["text"], d["intent"])
        self.n_train = len(d)
        self.index = index  # must be a TF-IDF index
        self.cfg = cfg

    def run(self, case: dict) -> dict:
        rec = _base(case, self.name)
        text = case["customer_text"]
        probs = self.clf.predict_proba([text])[0]
        rec["intent"] = self.clf.classes_[probs.argmax()]
        rec["intent_confidence"] = int(1 + round(4 * probs.max()))
        nn = self.index.search(text, k=1)
        rec["draft"] = nn[0]["brand_reply"] if nn else ""
        rec["retrieved"] = [{"case_id": n["case_id"], "similarity": n["similarity"]} for n in nn]
        rec["checks_passed"] = True
        reason = rule_reason(text)
        rec.update(route="escalate" if reason else "auto", reason_code=reason or "none",
                   reason_layer=1 if reason else None)
        return finalise(rec, self.cfg)
