from src.golden.lint import check

BASE = {"secondary_intent": None, "unclear": False, "should_escalate": "no", "escalation_reason": "none",
        "ideal_action": "Apologise and ask for the order details."}


def levels(rec, text):
    return {lvl for lvl, _ in check({**BASE, **rec}, text)}


def test_v11_marked_delivered_must_escalate():
    assert "ERROR" in levels({"intent": "delivered_not_received"}, "tracking says delivered but it isn't here")
    assert "ERROR" not in levels({"intent": "delivered_not_received", "should_escalate": "yes",
                                  "escalation_reason": "money_dispute"}, "tracking says delivered but it isn't here")


def test_unclear_rules():
    assert "ERROR" in levels({"intent": "other", "unclear": True}, "need help??")
    assert "ERROR" in levels({"intent": "service_complaint", "unclear": True}, "bad service")
    assert levels({"intent": "other", "unclear": True, "should_escalate": "yes",
                   "escalation_reason": "unclear_need"}, "need help??") == set()


def test_warnings_for_reason_without_evidence_and_reply_style_actions():
    assert "WARN" in levels({"intent": "delivery_late_or_missing", "should_escalate": "yes",
                             "escalation_reason": "conduct_complaint"}, "my package is 3 days late")
    assert "WARN" in levels({"intent": "delivery_late_or_missing",
                             "ideal_action": "Refunds take 5 business days, go to Your Account > Orders"}, "late")
    assert levels({"intent": "delivery_late_or_missing", "ideal_action": "Apologise and share <URL> to track it."},
                  "late package") == set()


def test_handed_to_resident_counts_as_marked_delivered():
    from src.golden.lint import MARKED_DELIVERED
    assert MARKED_DELIVERED.search("no it wasn't handed to resident as we haven't got it")
    assert MARKED_DELIVERED.search("informed 'handed to recipient' whilst nobody was home")
    assert not MARKED_DELIVERED.search("my order is 3 days late")


def test_said_delivered_phrasings_count():
    from src.golden.lint import MARKED_DELIVERED
    for t in ["it's showing order has been delivered but I haven't received",
              "a package that supposedly was delivered today",
              "It said it was delivered two days ago",
              "Amazon yesterday: your package is delivered. Me: There's no package"]:
        assert MARKED_DELIVERED.search(t), t


def test_auto_case_cannot_hand_over():
    from src.golden.lint import check
    rec = {"intent": "delivery_late_or_missing", "secondary_intent": None, "should_escalate": "no",
           "escalation_reason": "none", "unclear": False,
           "ideal_action": "Apologise, acknowledge the problem, and tell them a team member will look into it."}
    assert any(l == "ERROR" for l, _ in check(rec, "my parcel is late"))
