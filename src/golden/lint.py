"""Label checker: flags labels that break the WRITTEN rules. It never suggests what a label should be.

Run:  python -m src.golden.lint --set golden      (or --set dev)

Each finding names the rule it comes from. Errors contradict the policy or guide outright;
warnings are worth a second look (you may keep the label, tick Unsure and add a note).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml

from src.golden.store import latest_labels, read_jsonl

MARKED_DELIVERED = re.compile(r"(?:says|saying|shows|showing|marked|status|notification|tracking|handed)\b.{0,40}\bdeliver"
                              r"|\b(?:showing|shows|said|says|supposedly|apparently|is|was|been|being|has been)\s+(?:\w+\s+){0,3}delivered\b"
                              r"|\bhanded (?:to|over)\b|\b(?:delivered|handed) to (?:the )?(?:resident|recipient|customer|me)\b", re.I)
COURIER_WORDS = re.compile(r"\b(?:drivers?|couriers?|delivery (?:guy|man|boy|person|agent|driver)|postman|mailman|left (?:it |my |the )?(?:package|parcel)?|"
                           r"knock\w*|doorstep|safe place|attempted|handed|ups|fedex|usps|amzl|lasership|delhivery)\b", re.I)
LEGAL_WORDS = re.compile(r"\b(?:lawyer|attorney|sue|court|legal|police|fir|consumer forum|chargeback|safety|unsafe|threat\w*|"
                         r"harass\w*|walked in|break in|broke in|stolen)\b", re.I)
REPEAT_WORDS = re.compile(r"\b(?:again|second|third|2nd|3rd|times|already|still|repeated\w*|keeps?|every time|multiple|several|"
                          r"\d+ (?:days|weeks)|past week|contacted|called|chat\w*|dm\w*|emailed|transferred|support)\b", re.I)
ACCOUNT_WORDS = re.compile(r"\b(?:account|password|log ?in|sign ?in|hack\w*|locked|scam|fake|phish\w*|fraud|card)\b", re.I)


def check(rec: dict, text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    i, sec, esc, why = rec["intent"], rec.get("secondary_intent"), rec["should_escalate"], rec["escalation_reason"]
    unclear, action = rec.get("unclear"), (rec.get("ideal_action") or "")

    # --- errors: contradict the written policy/guide ---
    if i == "delivered_not_received" and (esc != "yes" or why not in ("money_dispute", "legal_or_safety", "account_security")):
        out.append(("ERROR", "policy v1.1: delivered_not_received always escalates as money_dispute"))
    if i == "other" and unclear and (esc != "yes" or why != "unclear_need"):
        out.append(("ERROR", "policy: other + Unclear escalates as unclear_need"))
    if unclear and i != "other":
        out.append(("ERROR", "guide rule 3: Unclear is ticked only with intent `other`"))
    if why == "unclear_need" and not (i == "other" and unclear):
        out.append(("ERROR", "policy: unclear_need is for intent `other` with Unclear ticked"))
    if i == "praise_thanks" and esc == "yes":
        out.append(("ERROR", "policy: praise_thanks never escalates"))
    if sec and sec == i:
        out.append(("ERROR", "secondary intent equals primary"))
    if i == "courier_conduct" and why not in ("conduct_complaint", "legal_or_safety"):
        out.append(("ERROR", "policy: courier_conduct escalates as conduct_complaint (or legal_or_safety if unsafe)"))
    if i == "account_security" and why == "none" and re.search(r"\b(?:hack\w*|someone|unauthori[sz]ed|compromised|scam|fake)\b", text, re.I):
        out.append(("ERROR", "policy reason 2: takeover / unknown activity / scam escalates as account_security"))

    if esc == "no" and re.search(r"team member|hand (?:it )?over|escalat", action, re.I):
        out.append(("ERROR", "not escalated, but the ideal action hands over to a team member; "
                             "escalate, or pick an action the automatic reply can do itself"))

    # --- warnings: the label may be fine, but check it against the rule ---
    if sec == "delivered_not_received" and not MARKED_DELIVERED.search(text):
        out.append(("WARN", "secondary delivered_not_received but the text doesn't say it was marked delivered"))
    if i == "delivered_not_received" and not MARKED_DELIVERED.search(text):
        out.append(("WARN", "delivered_not_received needs tracking to SAY delivered; is it just late (delivery_late_or_missing)?"))
    if why == "conduct_complaint" and not COURIER_WORDS.search(text):
        out.append(("WARN", "conduct_complaint is for driver/courier behaviour; no courier wording found"))
    if why == "legal_or_safety" and not LEGAL_WORDS.search(text):
        out.append(("WARN", "legal_or_safety needs a legal threat or a safety issue; none found in the text"))
    if why == "repeat_contact" and not REPEAT_WORDS.search(text):
        out.append(("WARN", "repeat_contact needs a repeat or earlier contact; no sign of one in the text"))
    if why == "account_security" and not ACCOUNT_WORDS.search(text):
        out.append(("WARN", "account_security reason but no account/password/scam wording in the text"))
    if i == "other" and not unclear and esc == "yes" and why not in ("account_security", "legal_or_safety"):
        out.append(("WARN", "off-topic `other` (not Unclear) normally doesn't escalate"))
    if len(action) > 220 or action.count('"') + action.count("“") + action.count("”") >= 2:
        out.append(("WARN", "ideal action looks like a full reply; write what the reply must DO (one line)"))
    if re.search(r"\b\d+\s?(?:business |working )?days?\b|→|\w\s*>\s*\w|your account\s*>", action.replace("<URL>", ""), re.I):
        out.append(("WARN", "ideal action names a timeframe or menu path; keep it free of specifics you can't verify"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--set", dest="which", choices=["dev", "golden"], default="golden")
    ap.add_argument("--errors-only", action="store_true")
    a = ap.parse_args()
    g = yaml.safe_load(open(a.config))["golden"]
    d = Path(g["out_dir"])
    cases = {c["case_id"]: c for c in read_jsonl(d / f"{a.which}_v{g['version']}_cases.jsonl")}
    labels = latest_labels(d / f"{a.which}_v{g['version']}_labels.jsonl")
    findings = []
    for cid, rec in labels.items():
        for level, msg in check(rec, cases[cid]["customer_text"]):
            if level == "ERROR" or not a.errors_only:
                findings.append((cases[cid]["order"], level, msg, cases[cid]["customer_text"]))
    findings.sort()
    for order, level, msg, text in findings:
        print(f"#{order:<4} {level:<5} {msg}\n       “{text[:110]}”")
    n_err = sum(f[1] == "ERROR" for f in findings)
    print(f"\n{len(labels)} labelled · {n_err} errors · {len(findings) - n_err} warnings"
          + ("" if findings else " · all clear"))
    print("Fix errors in the app (Go to case). Warnings: fix, or keep and tick Unsure with a note.")


if __name__ == "__main__":
    main()
