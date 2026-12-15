"""Deterministic lead-field extraction: name, phone, preferred_branch.

Precision over recall: every field is validated, and when the evidence is
ambiguous the extractor returns nothing rather than a guess. A wrong phone number
costs a sales call to a stranger; a missing one costs one follow-up question.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .text import nfc, normalize_digits, phonetic

PROFILE_PATH = Path(__file__).resolve().parent.parent / "business_profile.json"

# ---------------------------------------------------------------- phone ----

DIGIT_WORDS = {
    # English
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9",
    # Romanized Nepali (variants collapse further via phonetic())
    "sunya": "0", "shunya": "0", "sunna": "0", "ek": "1", "dui": "2", "do": "2", "tin": "3",
    "teen": "3", "char": "4", "chaar": "4", "panch": "5", "paanch": "5", "chha": "6",
    "cha": "6", "chhah": "6", "saat": "7", "sat": "7", "aath": "8", "ath": "8", "nau": "9",
    "nou": "9",
    # Devanagari
    "शून्य": "0", "सुन्य": "0", "एक": "1", "दुई": "2", "तीन": "3", "तिन": "3", "चार": "4",
    "पाँच": "5", "पाच": "5", "छ": "6", "सात": "7", "आठ": "8", "नौ": "9",
}
# Words that are digits only sometimes: 'cha'/'chha'/'छ' also mean "is",
# 'ek' means "a", 'do' is English. They may extend a run but are trimmed first.
AMBIGUOUS_DIGIT_WORDS = {"cha", "chha", "छ", "ek", "एक", "do", "oh", "one"}

MOBILE = re.compile(r"^9[78]\d{8}$")
LANDLINE = re.compile(r"^01\d{7}$")
# digit groups joined by spaces, dashes, dots, slashes, brackets or emoji
DIGIT_RUN = re.compile(r"\+?\d(?:[\d\s\-\.\/\(\)]|[←-⯿\U0001F000-\U0001FFFF️])*\d")
NOT_A_PHONE_CUES = re.compile(
    r"(order|invoice|receipt|ref|reference|txn|transaction|membership\s*(no|number|id)|"
    r"member\s*id|\bid\b|\bpan\b|account\s*(no|number)|अर्डर|सदस्यता\s*नम्बर|रसिद|खाता)"
    r"[\s:#\-]*$", re.IGNORECASE)


def _valid_phone(d: str) -> str | None:
    if d.startswith("977") and len(d) == 13:
        d = d[3:]
    if MOBILE.match(d) or LANDLINE.match(d):
        return d
    return None


def _business_numbers() -> set[str]:
    prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    return {re.sub(r"\D", "", n) for n in prof.get("business_contact_numbers", [])}


BUSINESS_NUMBERS = _business_numbers()


def _numeric_candidates(text: str) -> list[tuple[str, int]]:
    """(digits, start offset) for digit runs written with numerals."""
    out = []
    for m in DIGIT_RUN.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        out.append((digits, m.start()))
    return out


def _word_candidates(text: str) -> list[tuple[str, int]]:
    """Digits spelled out as words, possibly mixed with numerals.

    Builds maximal runs of digit-words/numerals, then trims ambiguous words from
    either end until the run validates (e.g. '... 9861122334 cha' -> drop 'cha').
    """
    toks = [(m.group(), m.start()) for m in re.finditer(r"[ऀ-ॿ]+|[A-Za-z]+|\d+", text)]
    out, run = [], []

    def flush():
        n = len(run)
        # try the whole run first, then drop up to 2 ambiguous words from each end
        for drop in range(0, 5):
            for lo in range(0, min(drop, 2) + 1):
                hi = n - (drop - lo)
                if hi - lo < 1 or drop - lo > 2:
                    continue
                dropped = run[:lo] + run[hi:]
                if any(w.lower() not in AMBIGUOUS_DIGIT_WORDS for w, _ in dropped):
                    continue
                seg = run[lo:hi]
                digits = "".join(w if w.isdigit() else DIGIT_WORDS[w.lower()] for w, _ in seg)
                if _valid_phone(digits):
                    out.append((digits, seg[0][1]))
                    return

    for tok, pos in toks:
        low = tok.lower()
        if tok.isdigit() or low in DIGIT_WORDS:
            run.append((tok, pos))
        else:
            flush()
            run = []
    flush()
    return out


def extract_phone(text: str, bot_texts: list[str] | None = None) -> tuple[str | None, str]:
    """Return (phone or None, reason). Reason is logged for error analysis."""
    text = normalize_digits(nfc(text))
    bot_digits = {re.sub(r"\D", "", m.group())
                  for t in (bot_texts or []) for m in DIGIT_RUN.finditer(normalize_digits(t))}
    cands = _numeric_candidates(text)
    word_cands = _word_candidates(text)
    seen, valid, rejected = set(), [], []
    for digits, pos in cands + word_cands:
        if digits in seen:
            continue
        seen.add(digits)
        phone = _valid_phone(digits)
        prefix = text[max(0, pos - 30):pos]
        if not phone:
            if len(digits) >= 7:
                rejected.append(f"invalid:{digits}")
            continue
        if NOT_A_PHONE_CUES.search(prefix):
            rejected.append(f"id-context:{digits}")
            continue
        if phone in BUSINESS_NUMBERS:
            rejected.append(f"business-number:{digits}")
            continue
        if phone in bot_digits:
            rejected.append(f"echo-of-bot:{digits}")
            continue
        valid.append(phone)
    valid = list(dict.fromkeys(valid))
    if len(valid) == 1:
        return valid[0], "ok"
    if len(valid) > 1:
        return None, "ambiguous:" + ",".join(valid)
    return None, ";".join(rejected) or "none"


# ----------------------------------------------------------------- name ----

NAME_STOP = {
    "looking", "moving", "interested", "not", "sure", "from", "here", "new", "a", "an", "the",
    "planning", "thinking", "trying", "going", "member", "student", "pregnant", "sorry", "fine",
    "good", "ok", "okay", "asking", "calling", "writing", "just", "also", "very", "really",
    "join", "hello", "hi", "sir", "madam", "ma'am", "in", "at", "on", "and",
}
LATIN_NAME_TOKEN = r"[A-Z][a-z]+(?:[\-'][A-Z]?[a-z]+)?"
DEVA_WORD = r"[ऀ-ॿ]+"

EN_STRONG = re.compile(rf"\b(?:my name is|name is|name:)\s+((?:{LATIN_NAME_TOKEN}\s?){{1,3}})",
                       re.IGNORECASE)
EN_WEAK = re.compile(rf"\b(?:I'm|I am|this is)\s+((?:{LATIN_NAME_TOKEN}\s?){{1,3}})")
ROM = re.compile(r"\b(?:mero\s+)?(?:naam|nam|name)\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)\s+(?:ho|hun|hu|haina)\b",
                 re.IGNORECASE)
DEVA_NAME = re.compile(rf"मेरो\s+नाम\s+((?:{DEVA_WORD}\s?){{1,3}}?)\s*(?:हो|हुँ|हुन्|[।,.!]|$)")
DEVA_MA = re.compile(rf"(?:^|[\s,।])म\s+((?:{DEVA_WORD}\s?){{1,2}}?)\s*हुँ")


def _clean_latin(name: str) -> str | None:
    parts = [p for p in name.strip().split() if p]
    keep = []
    for p in parts:
        if p.lower() in NAME_STOP:
            break
        keep.append(p)
    if not keep:
        return None
    return " ".join(w if any(c.isupper() for c in w) else w.capitalize() for w in keep)


def extract_name(text: str) -> tuple[str | None, str]:
    t = nfc(text)
    m = EN_STRONG.search(t)
    if m and (n := _clean_latin(m.group(1))):
        return n, "strong"
    m = DEVA_NAME.search(t)
    if m:
        n = m.group(1).strip()
        if n and n not in {"के", "को"}:
            return n, "strong"
    m = ROM.search(t)
    if m and (n := _clean_latin(m.group(1))):
        return n, "strong"
    m = EN_WEAK.search(t)
    if m and (n := _clean_latin(m.group(1))):
        return n, "weak"
    m = DEVA_MA.search(t)
    if m:
        return m.group(1).strip(), "weak"
    return None, "none"


# --------------------------------------------------------------- branch ----

BRANCH_ALIASES = {
    "Thamel": ["thamel", "thamal", "themel", "thamell", "थमेल", "ठमेल", "थामेल"],
    "Baluwatar": ["baluwatar", "baluatar", "baluwater", "balwatar", "baluwaatar", "baluwatr",
                  "बालुवाटार", "बालुवाटर", "बालुवटार", "बालुवाटा"],
    "Jhamsikhel": ["jhamsikhel", "jhamshikhel", "jhamsikel", "jhamsekhel", "jhamshikel",
                   "jhamsikhyal", "jhamsikhe", "झम्सिखेल", "झमसिखेल", "झम्सीखेल", "झाम्सिखेल"],
}
_ALIAS_PHON = {phonetic(a): b for b, al in BRANCH_ALIASES.items() for a in al if a.isascii()}
_ALIAS_DEVA = {a: b for b, al in BRANCH_ALIASES.items() for a in al if not a.isascii()}


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def branches_mentioned(text: str) -> list[str]:
    found = []
    t = nfc(text)
    for w in re.findall(r"[ऀ-ॿ]+", t):
        for alias, b in _ALIAS_DEVA.items():
            # Devanagari postpositions attach to the word: थमेलमा, बालुवाटारको
            if w.startswith(alias):
                found.append(b)
    for w in re.findall(r"[A-Za-z]+", t):
        p = phonetic(w)
        if p in _ALIAS_PHON:
            found.append(_ALIAS_PHON[p])
            continue
        if len(p) >= 6:
            for alias_p, b in _ALIAS_PHON.items():
                if _lev(p, alias_p) <= 1:
                    found.append(b)
                    break
    return list(dict.fromkeys(found))


def extract_branch(text: str) -> tuple[str | None, str]:
    found = branches_mentioned(text)
    if len(found) == 1:
        return found[0], "single-mention"
    if len(found) > 1:
        return None, "ambiguous:" + ",".join(found)
    return None, "none"


# ---------------------------------------------------------------- state ----

@dataclass
class LeadState:
    name: str | None = None
    phone: str | None = None
    preferred_branch: str | None = None
    trace: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"name": self.name, "phone": self.phone, "preferred_branch": self.preferred_branch}

    def missing_required(self) -> list[str]:
        return [k for k in ("name", "phone") if getattr(self, k) is None]


def update_leads(state: LeadState, customer_text: str, bot_texts: list[str]) -> LeadState:
    """Merge one customer turn into the state. Guarded overwrite:

    - phone: a new valid number replaces the old one (customers do correct numbers),
      but only a single unambiguous one.
    - name: a strong cue ('my name is') may overwrite; a weak cue ('I'm X') only fills
      an empty slot.
    - branch: a single mention fills or replaces; an ambiguous turn changes nothing.
    """
    phone, why_p = extract_phone(customer_text, bot_texts)
    name, why_n = extract_name(customer_text)
    branch, why_b = extract_branch(customer_text)
    if phone:
        state.phone = phone
    if name and (why_n == "strong" or state.name is None):
        state.name = name
    if branch:
        state.preferred_branch = branch
    state.trace = {"phone": why_p, "name": why_n, "branch": why_b}
    return state


def leads_from_conversation(history: list[dict], message: str) -> LeadState:
    """Rebuild lead state from customer turns only; bot turns are used to reject echoes."""
    state = LeadState()
    bot_texts: list[str] = []
    for turn in history:
        if turn.get("role") == "customer":
            update_leads(state, turn.get("text", ""), bot_texts)
        else:
            bot_texts.append(turn.get("text", ""))
    return update_leads(state, message, bot_texts)
