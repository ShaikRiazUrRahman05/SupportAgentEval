import json

import pandas as pd
import pytest

from src.golden.sample import allocate
from src.golden.store import intent_ids, latest_labels, load_cases, paths, save, validate

GOOD = {"case_id": "c1", "intent": "refund_or_return", "secondary_intent": None, "unclear": False,
        "sentiment": -1, "should_escalate": "yes", "escalation_reason": "money_dispute", "unsure": False,
        "ideal_action": "Apologise and ask them to reach out via the refund link.", "notes": None}


def test_allocation_respects_floor_total_and_capacity():
    counts = pd.Series({0: 500, 1: 300, 2: 10, 3: 2})
    a = allocate(counts, 40, floor=3)
    assert a.sum() == 40 and a[2] >= 3 and a[3] == 2 and a[0] > a[1]


def test_validation_rules():
    ids = intent_ids()
    assert validate(GOOD, ids) == []
    assert validate({**GOOD, "intent": ""}, ids)
    assert validate({**GOOD, "escalation_reason": "none"}, ids)            # escalate needs a reason
    assert validate({**GOOD, "should_escalate": "no"}, ids)                # no-escalate must be 'none'
    assert validate({**GOOD, "secondary_intent": "refund_or_return"}, ids)
    assert validate({**GOOD, "ideal_action": "  "}, ids)


def test_append_only_latest_wins_and_relabel_files(tmp_path):
    cases_path, labels_path = paths(str(tmp_path), 1, "golden")
    _, relabel_path = paths(str(tmp_path), 1, "relabel")
    assert relabel_path.name == "golden_v1_relabels.jsonl" and labels_path != relabel_path
    save(labels_path, GOOD, "golden")
    save(labels_path, {**GOOD, "intent": "billing_payment"}, "golden")
    latest = latest_labels(labels_path)
    assert latest["c1"]["intent"] == "billing_payment" and len(labels_path.read_text().splitlines()) == 2


def test_relabel_sample_is_fixed_and_subset(tmp_path):
    p = tmp_path / "golden_v1_cases.jsonl"
    p.write_text("\n".join(json.dumps({"case_id": f"c{i}", "order": i}) for i in range(1, 201)))
    a, b = load_cases(p, "relabel", 42), load_cases(p, "relabel", 42)
    assert [c["case_id"] for c in a] == [c["case_id"] for c in b] and len(a) == 40


@pytest.mark.parametrize("mode", ["dev", "golden"])
def test_app_renders_first_case(mode):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../app/label.py", default_timeout=30).run()
    assert not at.exception
    at.sidebar.radio[0].set_value(mode).run()
    assert not at.exception
    # either the next unlabelled case, or the "all labelled" message once a set is finished
    assert (at.subheader and at.subheader[0].value.startswith("Case #")) or \
        any("All cases in this set are labelled" in m.value for m in at.success)
