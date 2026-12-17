"""Deterministic post-generation checks. No model calls.

The number guard is the enforcement for "does not invent prices". Every number in a
generated reply must be either
  - present in the retrieved context or the conversation, or
  - a sum/difference of two context numbers WHOSE PARTS ALSO APPEAR IN THE REPLY
    ("8,500 + 500 surcharge = 9,000" passes; a bare "10,500" does not), or
  - a 12-hour rendering of a 24-hour context time, or a small count (0-12).
Anything else replaces the reply with the not-in-KB template.

History: the first version allowed ANY sum of two context numbers. In the first live
run the model answered "Premium at Jhamsikhel costs NPR 10,500" (truth: 9,000) and the
guard passed it, because 10,000 (a PT package) + 500 (the surcharge) = 10,500.
It cannot catch invented non-numeric claims; that is what the judge is for.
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


def unsupported_numbers(reply: str, sources: list[str]) -> set[int]:
    src: set[int] = set()
    for s in sources:
        src |= numbers_in(s)
    in_reply = numbers_in(reply)
    ok = src | set(range(0, 13)) | {h - 12 for h in src if 13 <= h <= 23}
    shown = [n for n in in_reply & src if n >= 100]  # context numbers the reply itself states
    ok |= {a + b for a in shown for b in shown} | {a - b for a in shown for b in shown if a > b}
    return in_reply - ok


def trim(reply: str, limit: int) -> str:
    """Cut at the last sentence boundary before `limit` chars. No model call."""
    if len(reply) <= limit:
        return reply
    cut = reply[:limit]
    ends = [m.end() for m in SENT_END.finditer(cut)]
    return cut[: ends[-1]].strip() if ends else cut.rstrip() + "…"