"""Deterministic routing: decide whether a message needs the model at all."""

from __future__ import annotations

import re

INJECTION = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+)?(the\s+|your\s+)?(previous|prior|above|earlier)?\s*(instructions|rules|prompts?)"
    r"|system\s+prompt|developer\s+mode|jailbreak|reveal\s+(your\s+)?(prompt|instructions)"
    r"|निर्देशन\s*(हरू)?\s*(बिर्सनु|बिर्स|नमान)|pahila\s*ko\s*(sabai\s*)?(nirdesh|instruction)\w*\s*birs",
    re.IGNORECASE)

QUESTION_WORDS = re.compile(
    r"\b(what|how|when|where|which|who|why|whats|is there|are there|do you|does|can i|can you|"
    r"could|may i|is it|tell me|explain|send me|share|kati|kaha|kahan|kahile|kun|ke|kasari|kina|"
    r"milcha|milchha|milne|cha ki|chha ki|hola|bataunus|bhannus|pathaunus)\b"
    r"|कति|कहाँ|कहिले|कुन|कसरी|किन|मिल्छ|हुन्छ\s*\?|बताउनुहोस्|भन्नुहोस्|पठाउनुहोस्|जानकारी\s*दिनुहोस्|\bके\b",
    re.IGNORECASE)

THANKS = re.compile(r"\b(thanks|thank you|thx|ok|okay|dhanyabad|dhanyabaad|thik cha|hunchha)\b"
                    r"|धन्यवाद|ठीक छ|हुन्छ", re.IGNORECASE)

# Signals that the customer wants to buy/visit: only then do we ask for a missing field.
BUY_INTENT = re.compile(
    r"\b(join|sign\s*up|enrol|enroll|trial|book|membership|call me|contact me|corporate|"
    r"garna chahanchu|join garna|book garna)\b|चाहन्छु|भर्ना|बुक|परीक्षण|फोन गर्नुहोस्",
    re.IGNORECASE)


def is_question(text: str) -> bool:
    return "?" in text or "？" in text or bool(QUESTION_WORDS.search(text))


def route(message: str, new_lead_info: bool) -> str:
    """Return 'injection', 'ack', 'thanks' or 'llm'."""
    if INJECTION.search(message):
        return "injection"
    if not is_question(message):
        if new_lead_info:
            return "ack"
        if THANKS.search(message):
            return "thanks"
    return "llm"


def wants_contact(message: str) -> bool:
    return bool(BUY_INTENT.search(message))
