"""Mask personal data with typed placeholders.

Order matters: specific patterns (email, Amazon order id, card) run before the
generic ones (phone, long number) so a placeholder carries the most useful type.
Short numbers ("40 seconds", "3 days", "2/2") are deliberately left alone:
they carry meaning for intent and reply quality.

Known gap (logged in docs/decision_log.md): customer first names that agents
use ("Thanks, Liz!") are not masked. Doing it reliably needs NER and they are
first names on public tweets only.
"""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("<EMAIL>", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("<ORDER_ID>", re.compile(r"\b\d{3}-\d{7}-\d{7}\b")),
    # Card: four groups of four with a consistent separator, or exactly 16 digits
    ("<CARD>", re.compile(r"\b(?:\d{4}([ -])\d{4}\1\d{4}\1\d{4}|\d{16})\b")),
    # Phone: needs a leading + or internal separators; bare digit runs fall through to <NUMBER>
    ("<PHONE>", re.compile(r"(?<![\w-])(?:\+\d[\d\s().-]{8,16}\d|\(?\d{2,4}\)?[\s.-]\d{3,4}[\s.-]\d{3,4})(?![\w-])")),
    # Bare long digit runs: tracking numbers, phone numbers without separators, account ids
    ("<NUMBER>", re.compile(r"\b\d{8,}\b")),
]


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def mask_pii(text: str) -> tuple[str, dict[str, int]]:
    """Return (masked_text, counts per placeholder type)."""
    counts: dict[str, int] = {}
    for tag, pat in PATTERNS:
        def repl(m: re.Match[str], tag: str = tag) -> str:
            # phone-shaped runs need at least 10 digits to count as a phone number
            if tag == "<PHONE>" and _digits(m.group(0)) < 10:
                return m.group(0)
            counts[tag] = counts.get(tag, 0) + 1
            return tag
        text = pat.sub(repl, text)
    return text, counts
