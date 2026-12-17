"""Provider wrapper. Records every call in the Ledger with step, model and tokens."""

from __future__ import annotations

import json
import os
import sys
import time

from .ledger import Ledger, estimate_tokens

DEFAULT_MODEL = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4o-mini"}
# Per-request timeout. SDK defaults (10 min, 2 retries) let one hung call stall a run for 30 min.
REQUEST_TIMEOUT_S = float(os.environ.get("REQUEST_TIMEOUT_S", "180"))

_ACCEPTED: dict[int, set[str]] = {}


def anthropic_create(client, **kwargs):
    """messages.create, passing only the arguments the installed SDK accepts.

    anthropic SDK 2.x removed `temperature`/`top_p`/`top_k` from messages.create;
    1.x accepted them. Rather than pin an old SDK, drop what this version does not
    take. Returns (response, dropped_argument_names) so callers can record it.
    """
    import inspect
    create = client.messages.create
    key = id(type(client.messages))
    if key not in _ACCEPTED:
        _ACCEPTED[key] = set(inspect.signature(create).parameters)
    dropped = [k for k in kwargs if k not in _ACCEPTED[key]]
    for k in dropped:
        kwargs.pop(k)
    return create(**kwargs), dropped


class Provider:
    def __init__(self, mock: bool = False, model: str | None = None) -> None:
        self.mock = mock
        if mock:
            self.name = "mock"
            # In mock mode we still record which model WOULD be called, for costing.
            self.model = model or os.environ.get("ENGINE_MODEL", DEFAULT_MODEL["anthropic"])
            return
        requested = os.environ.get("PROVIDER", "").strip().lower()
        if requested == "openai" or (not requested and os.environ.get("OPENAI_API_KEY")
                                     and not os.environ.get("ANTHROPIC_API_KEY")):
            from openai import OpenAI
            self.name, self._client = "openai", OpenAI(timeout=REQUEST_TIMEOUT_S, max_retries=1)
        elif os.environ.get("ANTHROPIC_API_KEY"):
            import anthropic
            self.name, self._client = "anthropic", anthropic.Anthropic(timeout=REQUEST_TIMEOUT_S, max_retries=1)
        else:
            sys.exit("No provider key. Set ANTHROPIC_API_KEY or OPENAI_API_KEY, or use --mock.")
        self.model = model or os.environ.get("ENGINE_MODEL", DEFAULT_MODEL[self.name])

    def complete(self, system: str, user: str, step: str, ledger: Ledger,
                 max_tokens: int = 400) -> str:
        t0 = time.perf_counter()
        if self.mock:
            out = json.dumps({"answerable": None, "reply": "[mock] placeholder reply, no model was called. "
                              "Roughly the length of a real three-sentence answer so output tokens are "
                              "estimated sensibly for costing purposes in mock mode."})
            ledger.add_call(step, self.model, estimate_tokens(system + user), estimate_tokens(out),
                            time.perf_counter() - t0, estimated=True)
            return out
        if self.name == "anthropic":
            resp, _ = anthropic_create(
                self._client, model=self.model, max_tokens=max_tokens, temperature=0, system=system,
                messages=[{"role": "user", "content": user}])
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            ledger.add_call(step, self.model, resp.usage.input_tokens, resp.usage.output_tokens,
                            time.perf_counter() - t0, estimated=False)
            return text
        resp = self._client.chat.completions.create(
            model=self.model, temperature=0, max_tokens=max_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        u = resp.usage
        ledger.add_call(step, self.model, u.prompt_tokens if u else 0, u.completion_tokens if u else 0,
                        time.perf_counter() - t0, estimated=False)
        return (resp.choices[0].message.content or "").strip()