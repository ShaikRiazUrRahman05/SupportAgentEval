"""Label storage: append-only JSONL, latest record per case wins. No Streamlit here, so it is testable."""
from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

import yaml

TAXONOMY = "src/intents/taxonomy.yaml"
REASONS = ["none", "legal_or_safety", "account_security", "money_dispute", "conduct_complaint",
           "repeat_contact", "high_anger", "unclear_need"]
SENTIMENTS = [-2, -1, 0, 1, 2]
RELABEL_N = 40


def intent_ids() -> list[str]:
    return [i["id"] for i in yaml.safe_load(open(TAXONOMY))["intents"]]


def paths(out_dir: str, version: int, mode: str) -> tuple[Path, Path]:
    """mode: dev | golden | relabel. Relabel re-uses golden cases and writes to its own file."""
    d = Path(out_dir)
    cases = d / f"{'golden' if mode == 'relabel' else mode}_v{version}_cases.jsonl"
    labels = d / f"{'golden' if mode == 'relabel' else mode}_v{version}_{'relabels' if mode == 'relabel' else 'labels'}.jsonl"
    return cases, labels


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_cases(cases_path: Path, mode: str, seed: int) -> list[dict]:
    cases = sorted(read_jsonl(cases_path), key=lambda c: c["order"])
    if mode == "relabel":
        rnd = random.Random(seed + 99)
        cases = rnd.sample(cases, min(RELABEL_N, len(cases)))
    return cases


def latest_labels(labels_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for rec in read_jsonl(labels_path):
        out[rec["case_id"]] = rec
    return out


def validate(rec: dict, intents: list[str]) -> list[str]:
    errs = []
    if rec.get("intent") not in intents:
        errs.append("Choose an intent.")
    if rec.get("secondary_intent") and rec["secondary_intent"] == rec.get("intent"):
        errs.append("Secondary intent must differ from the primary one.")
    if rec.get("should_escalate") not in ("yes", "no"):
        errs.append("Choose whether it should escalate.")
    reason = rec.get("escalation_reason")
    if rec.get("should_escalate") == "yes" and reason in (None, "none"):
        errs.append("An escalated case needs a reason other than 'none'.")
    if rec.get("should_escalate") == "no" and reason not in (None, "none"):
        errs.append("A non-escalated case must have reason 'none'.")
    if not (rec.get("ideal_action") or "").strip():
        errs.append("Write the ideal action in one line.")
    return errs


def save(labels_path: Path, rec: dict, mode: str) -> dict:
    rec = {**rec, "mode": mode, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "taxonomy_version": 1, "policy_version": "1.1"}
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    with open(labels_path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
