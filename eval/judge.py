"""Claim-level groundedness judge (live runs only; outside the per-message budget).

Used by eval/validate_metrics.py, which first measures the judge against a
perturbation set with KNOWN labels before its numbers are trusted on system output.
"""

from __future__ import annotations

import json
import re

JUDGE_MODEL = "claude-sonnet-5-5"  # a stronger model than the engine's, and a different one

PROMPT = """You check whether a customer-support reply is fully supported by the CONTEXT.
Split the REPLY into atomic factual claims about the business (prices, times, places, rules, what exists or does not exist).
Ignore greetings, offers to help, and contact details. A claim is supported only if the CONTEXT states it or it follows by simple arithmetic from CONTEXT numbers.
The reply may be in English, Nepali (Devanagari) or romanized Nepali; the context may be in another of these.

CONTEXT:
{context}

REPLY:
{reply}

Return JSON only: {{"claims": [{{"claim": "...", "supported": true|false}}], "is_refusal": true|false}}
"is_refusal" is true only if the reply says it does not have / cannot give the requested information."""


def judge(client, context: str, reply: str) -> dict:
    from engine.llm import anthropic_create
    resp, _ = anthropic_create(client, model=JUDGE_MODEL, max_tokens=800, temperature=0,
                               messages=[{"role": "user", "content": PROMPT.format(context=context, reply=reply)}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    m = re.search(r"\{.*\}", text, re.S)
    obj = json.loads(m.group()) if m else {"claims": [], "is_refusal": False}
    obj["grounded"] = all(c.get("supported") for c in obj.get("claims", []))
    obj["usage"] = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
    return obj
