import numpy as np
import pandas as pd

from src.intents.common import cluster_terms, for_vectorizer
from src.intents.compare import overlap_table, verdict


def test_vectorizer_text_drops_placeholders_and_apostrophes():
    assert for_vectorizer("Don't <ORDER_ID> charge <URL>") == "dont   charge  "


def test_overlap_and_verdicts():
    # topic 0 sits wholly inside cluster 5, which also holds topic 1 -> robust but broader
    a = pd.Series([0, 0, 0, 0, 1, 1, 1, 1, 2, 2, -1])
    b = pd.Series([5, 5, 5, 5, 5, 5, 5, 5, 7, 8, 7])
    t = overlap_table(a, b)
    assert t.loc[0, "match"] == 5 and t.loc[0, "share_of_topic"] == 1.0 and t.loc[0, "share_of_match"] == 0.5
    assert -1 not in t.index
    assert verdict(1.0, 0.9) == "robust"
    assert verdict(1.0, 0.4) == "robust (inside a broader cluster)"
    assert verdict(0.35, 0.8) == "partial"
    assert verdict(0.2, 0.9) == "method-specific"


def test_cluster_terms_pick_distinguishing_words():
    texts = pd.Series(["refund refund money back"] * 5 + ["password hacked account locked"] * 5)
    labels = np.array([0] * 5 + [1] * 5)
    terms = cluster_terms(texts, labels, top_n=3)
    assert "refund" in terms[0] and "hacked" in terms[1]
