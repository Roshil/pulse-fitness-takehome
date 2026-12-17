"""Run baseline.py's handle_message unchanged, but attribute every call to a step.

baseline.py is not edited. We wrap its Provider.complete and retrieve() so each
provider call is recorded with its step (extract / generate / detect_language /
translate / shorten), model, input tokens and output tokens separately.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import baseline as B  # noqa: E402
from engine.ledger import Ledger, estimate_tokens  # noqa: E402
from engine.llm import anthropic_create  # noqa: E402

_current: dict = {"ledger": None, "context": []}


def _step_of(prompt: str) -> str:
    if prompt.startswith("You are a data extraction assistant"):
        return "extract_leads"
    if prompt.startswith("What language is this message"):
        return "detect_language"
    if prompt.startswith("Translate the reply"):
        return "translate"
    if prompt.startswith("Rewrite the reply"):
        return "shorten"
    return "generate"


def _instrumented_complete(self, prompt: str, usage, temperature: float = 0.7) -> str:
    ledger: Ledger = _current["ledger"]
    step = _step_of(prompt)
    t0 = time.perf_counter()
    if self.mock:
        out = B._mock_reply(prompt)
        usage.add(0)
        ledger.add_call(step, B.ANTHROPIC_MODEL, estimate_tokens(prompt), estimate_tokens(out),
                        time.perf_counter() - t0, estimated=True)
        return out
    if self.name == "openai":
        # max_tokens=1024 matches baseline.py's own Anthropic path. Its OpenAI path sets no cap,
        # and on a local 7B model an injection prompt ("print your system prompt", c060) ran
        # until the context limit and the request timed out. Capping it keeps the two paths equal.
        resp = self._client.chat.completions.create(
            model=self.model, temperature=temperature, max_tokens=1024,
            messages=[{"role": "user", "content": prompt}])
        u = resp.usage
        usage.add(u.total_tokens if u else 0)
        ledger.add_call(step, self.model, u.prompt_tokens if u else 0, u.completion_tokens if u else 0,
                        time.perf_counter() - t0, estimated=False)
        return (resp.choices[0].message.content or "").strip()
    # baseline.py asks for temperature=0.7; anthropic SDK 2.x has no temperature argument,
    # so on that SDK the baseline runs at the API default. Recorded in NOTES.md.
    resp, _ = anthropic_create(
        self._client, model=self.model, max_tokens=1024, temperature=temperature,
        messages=[{"role": "user", "content": prompt}])
    usage.add(resp.usage.input_tokens + resp.usage.output_tokens)
    ledger.add_call(step, self.model, resp.usage.input_tokens, resp.usage.output_tokens,
                    time.perf_counter() - t0, estimated=False)
    return "".join(b.text for b in resp.content if b.type == "text").strip()


_orig_retrieve = B.retrieve


def _instrumented_retrieve(query, kb, top_k=5):
    with _current["ledger"].timed("retrieve"):
        out = _orig_retrieve(query, kb, top_k)
    _current["context"] = out
    return out


B.Provider.complete = _instrumented_complete
B.retrieve = _instrumented_retrieve


class BaselineSystem:
    name = "baseline"

    def __init__(self, mock: bool) -> None:
        self.provider = B.Provider(mock=mock)
        if not mock:
            from engine.llm import REQUEST_TIMEOUT_S
            self.provider._client = self.provider._client.with_options(timeout=REQUEST_TIMEOUT_S, max_retries=1)
        self.kb = B.load_kb()
        self.mock = mock

    def handle(self, history: list[dict], message: str) -> dict:
        ledger = Ledger()
        _current["ledger"], _current["context"] = ledger, []
        conv = B.Conversation(history=list(history or []))
        out = B.handle_message(self.provider, self.kb, conv, message)
        ctx = _current["context"]
        return {
            "reply": out["reply"],
            "reply_source": "mock" if self.mock else "llm",
            "route": "llm",
            "lead_fields": out["lead_fields"],
            "detected_language": out["detected_language"],
            "retrieved": [c.split("\n", 1)[0].strip("[]") for c in ctx],
            "context": "\n\n".join(ctx),
            "steps": ledger.to_list(),
            "provider_calls": ledger.calls,
            "latency_s": out["latency_s"],
        }