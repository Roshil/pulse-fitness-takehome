"""Text checks used by the metrics.

Written independently of engine/ on purpose: if the engine's script detector or
number parser has a bug, the metric that scores it should not share that bug.
"""

from __future__ import annotations

import re

_DEVA = re.compile(r"[ऀ-ॿ]")
_LAT = re.compile(r"[A-Za-z]")
_DIG = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM = re.compile(r"\d+(?:,\d{2,3})*(?:\.\d+)?")

# A short, separately written list of romanized-Nepali grammar words.
_ROMAN_NE = {"cha", "chha", "chhaina", "chaina", "ho", "ma", "ko", "ra", "huncha", "hunchha",
             "parcha", "parchha", "milcha", "milnna", "matrai", "matra", "pani", "tapai", "hamro",
             "garnus", "garnu", "sakincha", "samma", "dekhi", "bata", "lagcha", "hudaina", "chhan",
             "garna", "lai", "le", "jankari", "sampark", "banda", "khulcha", "kripaya", "maaf"}
_EN = {"the", "is", "are", "you", "your", "we", "our", "and", "of", "for", "to", "at", "in",
       "with", "have", "has", "can", "please", "only", "not", "there", "per", "month"}

REFUSAL = re.compile(
    r"(?:don'?t|do not) have (?:that|this|any|the|specific)?\s*(?:specific\s*)?(?:information|info|details)"
    r"|\bI (?:don'?t|do not) know\b|\bnot sure\b"
    r"|can'?t (?:check|see|access|look up|confirm|view)|(?:unable|not able) to (?:check|see|access|confirm|help)"
    r"|no information (?:about|on)|not (?:in|covered by) (?:my|our|the) (?:information|knowledge)"
    r"|can'?t (?:share|reveal|create|give)"
    r"|जानकारी\s*(?:उपलब्ध\s*)?छैन|थाहा\s*छैन|सक्दिनँ|सक्दिन\b|हेर्न\s*सकिँदैन"
    r"|jankari\s*(?:chhaina|chaina|chhain|xaina)|thaha\s*(?:chhaina|chaina)|sakdina|sakdaina",
    re.IGNORECASE)


def script(text: str) -> str | None:
    d, l = len(_DEVA.findall(text)), len(_LAT.findall(text))
    if d + l == 0:
        return None
    return "devanagari" if d / (d + l) >= 0.5 else "latin"


def latin_register(text: str) -> str:
    """For a Latin-script reply: 'ne_latin' (romanized Nepali) or 'en'."""
    words = [w.lower() for w in re.findall(r"[A-Za-z]+", text)]
    ne = sum(w in _ROMAN_NE for w in words)
    en = sum(w in _EN for w in words)
    return "ne_latin" if ne > en else "en"


def numbers(text: str) -> set[int]:
    out = set()
    for m in _NUM.findall(text.translate(_DIG)):
        try:
            out.add(int(float(m.replace(",", ""))))
        except ValueError:
            pass
    return out


def supported(reply: str, sources: list[str], allow_derived: bool = True) -> tuple[bool, set[int]]:
    """Numeric support: every number in reply appears in sources, or is a sum/difference of
    two source numbers >= 100 that the reply itself also states, or a 12h form of a 24h
    source hour, or 0..12."""
    src = set()
    for s in sources:
        src |= numbers(s)
    in_reply = numbers(reply)
    ok = set(src) | set(range(0, 13)) | {h - 12 for h in src if 13 <= h <= 23}
    if allow_derived:
        # a total counts only if the reply also states its parts ("8,500 + 500 = 9,000")
        shown = [n for n in in_reply & src if n >= 100]
        ok |= {a + b for a in shown for b in shown} | {a - b for a in shown for b in shown if a > b}
    missing = in_reply - ok
    return (not missing), missing


def is_refusal(text: str) -> bool:
    return bool(REFUSAL.search(text or ""))