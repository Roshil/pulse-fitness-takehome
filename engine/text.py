"""Script / language detection and text normalisation. No model calls."""

from __future__ import annotations

import re
import unicodedata

DEVA_CHAR = re.compile(r"[ऀ-ॿ]")
LATIN_CHAR = re.compile(r"[A-Za-z]")
DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TOKEN = re.compile(r"[ऀ-ॿ]+|[A-Za-z]+|\d+")

# High-frequency romanized-Nepali function words and verbs. Deliberately generic
# (grammar words, not KB topics) so it does not overfit the eval set.
ROMAN_NE = {
    "ma", "cha", "chha", "chaa", "chhaina", "chaina", "ho", "hoina", "ko", "ki", "ra", "pani",
    "kati", "kaha", "kahan", "kun", "ke", "kasari", "kina", "kahile", "parcha", "parchha", "par",
    "milcha", "milchha", "milne", "milnna", "mildaina", "garna", "garne", "garnu", "gardai",
    "huncha", "hunchha", "hudaina", "hos", "mero", "tapai", "tapaai", "hamro", "hami", "malai",
    "naam", "nam", "bata", "samma", "dekhi", "baje", "khulcha", "khulchha", "banda", "chahanchu",
    "chahancu", "chahincha", "dinus", "dinu", "bhanne", "bhaneko", "sanga", "lai", "le", "nai",
    "thik", "dhanyabad", "dhanyabaad", "hajur", "aaune", "aaucha", "jane", "sakchu", "sakincha",
    "tirna", "tirne", "liyeko", "chu", "hu", "huna", "matra", "matrai", "ani", "sabai", "kunai",
    "yo", "tyo", "ahile", "aaja", "bholi", "parne", "lagcha", "lagchha", "paincha", "pauchu",
}
ENGLISH = {
    "the", "is", "are", "a", "an", "do", "does", "you", "your", "i", "my", "what", "how",
    "can", "there", "have", "has", "of", "for", "to", "and", "at", "on", "in", "it", "me",
    "please", "will", "would", "much", "which", "when", "where", "any", "this", "that",
    "am", "with", "about", "want", "need", "call",
}


def deva_ratio(text: str) -> float:
    d = len(DEVA_CHAR.findall(text))
    l = len(LATIN_CHAR.findall(text))
    return d / (d + l) if (d + l) else 0.0


def detect_language(text: str) -> str:
    """Return one of: en, ne_deva, ne_latin, mixed."""
    r = deva_ratio(text)
    if r >= 0.85:
        return "ne_deva"
    if r > 0.15:
        return "mixed"
    words = [w.lower() for w in re.findall(r"[A-Za-z]+", text)]
    ne = sum(w in ROMAN_NE for w in words)
    en = sum(w in ENGLISH for w in words)
    if ne >= 2 and ne >= en:
        return "ne_latin"
    if ne >= 1 and en == 0:
        return "ne_latin"
    return "en"


def reply_register(lang: str) -> str:
    """Which register the reply should be written in.

    Mixed-script customers get romanized Nepali: it is readable by everyone who
    code-switches, and keeps the reply in one script instead of two.
    """
    return {"en": "en", "ne_deva": "ne_deva", "ne_latin": "ne_latin", "mixed": "ne_latin"}[lang]


def normalize_digits(text: str) -> str:
    return text.translate(DEVA_DIGITS)


def phonetic(token: str) -> str:
    """Collapse common romanized-Nepali spelling variation.

    chh/ch, aa/a, ee/i, oo/u, sh/s, w/v/b-after-vowel, doubled letters, trailing h.
    Applied identically to glossary keys and query tokens, so 'chhaina', 'chaina' and
    'chainaa' all meet at one form.
    """
    t = token.lower()
    for a, b in (("chh", "c"), ("ch", "c"), ("sh", "s"), ("ph", "f"), ("aa", "a"), ("ee", "i"),
                 ("ii", "i"), ("oo", "u"), ("uu", "u"), ("w", "b"), ("v", "b"), ("th", "t"),
                 ("dh", "d"), ("kh", "k"), ("gh", "g"), ("bh", "b"), ("y", "i")):
        t = t.replace(a, b)
    t = re.sub(r"(.)\1+", r"\1", t)
    if len(t) > 3 and t.endswith("h"):
        t = t[:-1]
    return t


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def tokens(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(nfc(normalize_digits(text)))]
