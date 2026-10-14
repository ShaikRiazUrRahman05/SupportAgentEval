"""Layer 1 of the escalation router: deterministic rules taken from docs/escalation_policy.md.

Written from the policy text, independently of the golden-set sampler's risk keywords
(src/golden/sample.py), so the risk-enriched slice cannot simply reward the sampler's own list.
Rules return the FIRST policy reason that matches, in policy order. They aim for precision on
clear cases; the LLM (layer 2) handles nuance.
"""
from __future__ import annotations

import re

# Order matters: same order as the policy table.
RULES: list[tuple[str, re.Pattern[str]]] = [
    ("legal_or_safety", re.compile(
        r"\b(?:lawyer|attorney|sue|suing|lawsuit|legal action|court|police|fir|consumer forum|ombudsman|"
        r"trading standards|chargeback|report(?:ing)? you to|bbb|unsafe|walked (?:in|into)|broke into|"
        r"threaten\w*|harass\w*|assault\w*)\b", re.I)),
    ("account_security", re.compile(
        r"\b(?:hack(?:ed|er)?|compromised|phishing|someone (?:else )?(?:logged|changed|used|ordered|is using)|"
        r"unauthori[sz]ed (?:login|access|order|purchase)s?|account (?:was |is |got )?(?:locked|suspended|taken over)|"
        r"locked out|can'?t (?:log|sign) ?in|password reset|reset (?:my )?password|scam (?:email|text|call|message))\b", re.I)),
    ("money_dispute", re.compile(
        r"\b(?:charged (?:me )?(?:twice|again|double|two times)|double[- ]charged|unauthori[sz]ed (?:charge|transaction|payment|debit)s?|"
        r"(?:charged|debited|deducted) .{0,40}(?:twice|\d+ ?times|without|but (?:not|no|never))|"
        r"(?:still|never|not) (?:got|received|recieved|get) (?:my |the |a )?refund|refund .{0,30}(?:not|never|still|yet to)|"
        r"(?:says|saying|shows|showing|marked|status|notification|tracking)\b.{0,40}\bdelivered\b.{0,100}"
        r"(?:not|never|haven'?t|hasn'?t|didn'?t|no sign|nowhere))", re.I)),
    ("conduct_complaint", re.compile(
        r"\b(?:driver|courier|delivery (?:guy|man|boy|person|driver|agent)|postman|associate)\b.{0,60}"
        r"\b(?:rude|threw|thrown|throw|abus\w*|lied|lying|attitude|shout\w*|swore|cursed|refused)\b", re.I)),
    ("repeat_contact", re.compile(
        r"\b(?:(?:second|third|fourth|2nd|3rd|4th|\d+(?:st|nd|rd|th)) time|again and again|yet again|"
        r"(?:already|have|i'?ve) (?:contacted|called|emailed|e-mailed|dm'?e?d|messaged|chatted|spoken|complained)|"
        r"still (?:no|not) (?:reply|response|resolved|sorted|fixed)|transferred .{0,15}times|keeps? happening|"
        r"(?:multiple|several|many|\d+) (?:times|orders|calls|emails|chats))\b", re.I)),
    ("high_anger", re.compile(
        r"\b(?:fuck\w*|shit\w*|wtf|bullshit|crap|bloody|damn|pissed|closing my account|close my account|"
        r"never (?:again|order|ordering|shop|shopping|buy|buying|use|using) (?:from |with )?(?:amazon|you)?|"
        r"done with (?:amazon|you)|cancel(?:l?ing)? my (?:prime|account|membership)|i'?m done)\b", re.I)),
]
CAPS_WORD = re.compile(r"\b[A-Z]{4,}\b")
PLACEHOLDER = re.compile(r"<[A-Z_]+>")


def rule_reason(text: str) -> str | None:
    """First policy reason whose rule matches, or None."""
    for reason, pattern in RULES:
        if pattern.search(text):
            return reason
    # all-caps fury: three or more shouted words, placeholders excluded
    if len(CAPS_WORD.findall(PLACEHOLDER.sub(" ", text))) >= 3:
        return "high_anger"
    return None
