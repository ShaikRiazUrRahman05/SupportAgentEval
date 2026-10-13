"""Text cleaning: mentions, URLs, HTML entities, whitespace, brand sign-offs.

Cleaning is deliberately conservative: it removes Twitter plumbing (leading
@handles, t.co links) but keeps the customer's own words, emoji and casing,
because tone matters for escalation.
"""
from __future__ import annotations

import html
import re

LEADING_MENTIONS = re.compile(r"^(?:\s*@\w+)+\s*")
URL = re.compile(r"https?://\S+")
NUMERIC_MENTION = re.compile(r"@\d+\b")  # anonymised customer ids in the dataset
WHITESPACE = re.compile(r"\s+")

# Amazon agents sign replies with initials: "...help you. ^SC" or "...1/2^SC"
SIGNOFF = re.compile(r"\s*\^\s*([A-Za-z]{1,4})\s*$")
# Multi-part markers at the end of a reply: "1/2", "(2/2)"
PART_MARKER = re.compile(r"\s*[\(\[]?\b(\d)\s*/\s*(\d)\b[\)\]]?\s*$")


def clean_text(text: str | None) -> str:
    """Strip leading @handles, decode HTML, replace URLs, anonymise mid-text user mentions."""
    if not isinstance(text, str):
        return ""
    t = html.unescape(text)
    t = LEADING_MENTIONS.sub("", t)
    t = URL.sub("<URL>", t)
    t = NUMERIC_MENTION.sub("<USER>", t)
    return WHITESPACE.sub(" ", t).strip()


def split_signoff(text: str) -> tuple[str, str | None]:
    """Remove a trailing agent sign-off. Returns (text_without_signoff, initials or None)."""
    m = SIGNOFF.search(text)
    if not m:
        return text, None
    return text[: m.start()].rstrip(), m.group(1)


def part_marker(text: str) -> tuple[int, int] | None:
    """Return (part, total) if the text ends in a marker like '1/2', else None."""
    m = PART_MARKER.search(text)
    if not m:
        return None
    part, total = int(m.group(1)), int(m.group(2))
    if 1 <= part <= total <= 9:
        return part, total
    return None


def strip_part_marker(text: str) -> str:
    return PART_MARKER.sub("", text).rstrip() if part_marker(text) else text


def clean_brand_reply(text: str | None) -> tuple[str, str | None, bool]:
    """Clean a brand tweet.

    Returns (text, initials, is_partial). Sign-off and part marker are removed in
    either order ("...(1/2)^HR" and "...^OG 1/2" both occur).
    """
    t = clean_text(text)
    partial = part_marker(t) is not None
    t = strip_part_marker(t)
    t, initials = split_signoff(t)
    partial = partial or part_marker(t) is not None
    t = strip_part_marker(t)
    return t, initials, partial


def n_tokens(text: str) -> int:
    """Word count ignoring placeholders like <URL>."""
    return len(re.findall(r"[^\W\d_]{2,}", re.sub(r"<[A-Z_]+>", " ", text)))
