"""Per-step usage ledger.

Every provider call is recorded with the step that made it, the model, input and
output tokens separately, and wall time. Deterministic steps are recorded too
(with zero tokens) so latency can be attributed per step. This replaces the
baseline's single summed integer.
"""

from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

PRICES_PATH = Path(__file__).resolve().parent.parent / "config" / "prices.json"

_DEVA = re.compile(r"[ऀ-ॿ]")
_LATIN = re.compile(r"[A-Za-z]")


def estimate_tokens(text: str) -> int:
    """Token estimate for mock runs only.

    chars/4 (what the baseline mock used) badly undercounts Devanagari, which BPE
    tokenizers split into far more pieces per character. We use ~4 chars/token for
    Latin, ~1.6 for Devanagari, ~2 for everything else. It is an estimate; the
    same estimator is applied to every system in a mock run, so comparisons hold.
    Live runs use the provider's reported usage instead.
    """
    deva = len(_DEVA.findall(text))
    latin = len(_LATIN.findall(text))
    other = len(text) - deva - latin
    return max(1, round(latin / 4 + deva / 1.6 + other / 2))


def load_prices() -> dict:
    return json.loads(PRICES_PATH.read_text(encoding="utf-8"))


@dataclass
class StepRecord:
    step: str
    provider_call: bool
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    estimated: bool = False


@dataclass
class Ledger:
    records: list[StepRecord] = field(default_factory=list)

    @contextmanager
    def timed(self, step: str):
        """Time a deterministic (no provider call) step."""
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.records.append(StepRecord(step=step, provider_call=False,
                                           latency_s=time.perf_counter() - t0))

    def add_call(self, step: str, model: str, input_tokens: int, output_tokens: int,
                 latency_s: float, estimated: bool) -> None:
        self.records.append(StepRecord(step, True, model, input_tokens, output_tokens,
                                       latency_s, estimated))

    @property
    def calls(self) -> int:
        return sum(r.provider_call for r in self.records)

    def to_list(self) -> list[dict]:
        return [asdict(r) for r in self.records]


def cost_usd(rec: dict, prices: dict, price_as: str | None = None) -> float:
    if not rec.get("provider_call"):
        return 0.0
    model = price_as or rec.get("model")
    p = prices.get(model)
    if not p:
        return 0.0
    return (rec["input_tokens"] * p["input"] + rec["output_tokens"] * p["output"]) / 1e6
