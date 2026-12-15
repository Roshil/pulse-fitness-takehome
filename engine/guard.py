"""Deterministic post-generation checks. No model calls.

The number guard is the enforcement for "does not invent prices": every number
in a generated reply must come from the retrieved context, the conversation, or
be derivable from two context numbers by + or - (so 8,500 + 500 = 9,000 passes),
or be a 12-hour rendering of a 24-hour context time. Anything else replaces the
reply with the not-in-KB template. It catches invented numbers; it cannot catch
invented non-numeric claims, which is why groundedness is also measured by a judge.
"""

from __future__ import annotations

import re

from .text import normalize_digits

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
SENT_END = re.compile(r"[.!?।]")


def numbers_in(text: str) -> set[int]:
    out = set()
    for m in NUM.findall(normalize_digits(text)):
        m = m.replace(",", "").rstrip(".")
        try:
            out.add(int(float(m)))
        except ValueError:
            continue
    return out


def allowed_numbers(sources: list[str]) -> set[int]:
    base = set()
    for s in sources:
        base |= numbers_in(s)
    derived = set(base)
    big = [n for n in base if n >= 100]
    for a in big:
        for b in big:
            derived.add(a + b)
            if a > b:
                derived.add(a - b)
    derived |= {h - 12 for h in base if 13 <= h <= 23}
    derived |= set(range(0, 13))  # counting words ("3 branches", "2 sessions") are low-risk
    return derived


def unsupported_numbers(reply: str, sources: list[str]) -> set[int]:
    return numbers_in(reply) - allowed_numbers(sources)


def trim(reply: str, limit: int) -> str:
    """Cut at the last sentence boundary before `limit` chars. No model call."""
    if len(reply) <= limit:
        return reply
    cut = reply[:limit]
    ends = [m.end() for m in SENT_END.finditer(cut)]
    return cut[: ends[-1]].strip() if ends else cut.rstrip() + "…"
