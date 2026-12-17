"""Metric computation. Pure functions over (records, outputs)."""

from __future__ import annotations

import copy
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from engine.ledger import cost_usd, load_prices

from .textcheck import is_refusal, latin_register, numbers, script, supported

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("name", "phone", "preferred_branch")
SCRIPT_FOR = {"en": "latin", "ne_latin": "latin", "ne_deva": "devanagari", "mixed": "either"}


# ------------------------------------------------------------------ labels

def apply_fixes(records: list[dict]) -> list[dict]:
    fixes = json.loads((ROOT / "eval" / "label_fixes.json").read_text(encoding="utf-8"))["fixes"]
    out = copy.deepcopy(records)
    by_id = {r["id"]: r for r in out}
    for f in fixes:
        if f["id"] not in by_id:  # running on a subset (--limit)
            continue
        r = by_id[f["id"]]
        path = f["field"].split(".")
        tgt = r
        for p in path[:-1]:
            tgt = tgt[p]
        tgt[path[-1]] = f["corrected"]
        for k, v in (f.get("also") or {}).items():
            r[k] = v
    return out


# ------------------------------------------------------------------ helpers

def _norm(field: str, v):
    if v is None:
        return None
    v = str(v).strip()
    if not v:
        return None
    if field == "phone":
        return "".join(c for c in v.translate(str.maketrans("०१२३४५६७८९", "0123456789")) if c.isdigit())
    return " ".join(v.casefold().split())


def p95(xs: list[float]) -> float:
    if not xs:
        return float("nan")
    s = sorted(xs)
    return s[min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)]


def _rate(n: int, d: int) -> dict:
    return {"value": (n / d) if d else None, "n": n, "of": d}


# ------------------------------------------------------------------ metrics

def lead_metrics(records, outputs) -> dict:
    res = {}
    for f in FIELDS:
        tp = wrong = spurious = fn = 0
        for r, o in zip(records, outputs):
            g, p = _norm(f, r["expected_lead_fields"][f]), _norm(f, o["lead_fields"].get(f))
            if p is not None and g is not None:
                tp += p == g
                wrong += p != g
            elif p is not None:
                spurious += 1
            elif g is not None:
                fn += 1
        pred, gold = tp + wrong + spurious, tp + wrong + fn
        res[f] = {"precision": tp / pred if pred else None, "recall": tp / gold if gold else None,
                  "tp": tp, "wrong_value": wrong, "spurious": spurious, "missed": fn,
                  "predicted": pred, "gold": gold}
    return res


def retrieval_metrics(records, outputs) -> dict:
    by = defaultdict(lambda: [0, 0, 0.0])
    for r, o in zip(records, outputs):
        gold = set(r.get("kb_doc_ids") or [])
        if not gold or not o.get("retrieved"):
            if gold and o.get("route") == "llm":
                by[r["lang_mode"]][1] += 1
                by["ALL"][1] += 1
            continue
        docs = {c.split("#")[0] for c in o["retrieved"]}
        for key in (r["lang_mode"], "ALL"):
            by[key][0] += bool(gold & docs)
            by[key][1] += 1
            by[key][2] += len(gold & docs) / len(gold)
    return {k: {"hit_rate": v[0] / v[1] if v[1] else None, "doc_recall": v[2] / v[1] if v[1] else None,
                "n": v[1]} for k, v in by.items()}


def context_coverage(records, outputs) -> dict:
    """Does the context the model actually saw contain the answer?

    For each answerable item with a reference answer: the share of the reference's
    numbers (>12, excluding numbers the customer typed) present in the retrieved
    context, with totals of two context numbers counted. Doc-level hit rate cannot
    see a right-doc-wrong-section miss; this can.
    """
    hit = tot = full = n_items = 0
    partial = []
    for r, o in zip(records, outputs):
        ref = r.get("reference_answer")
        if not (r.get("kb_answerable") and ref and o.get("route") == "llm"):
            continue
        want = numbers(ref) - set(range(0, 13)) - numbers(r["message"])
        if not want:
            continue
        have = numbers(o.get("context", ""))
        big = [n for n in have if n >= 100]
        have |= {a + b for a in big for b in big}
        h = len(want & have)
        hit, tot, n_items = hit + h, tot + len(want), n_items + 1
        full += h == len(want)
        if h < len(want):
            partial.append(r["id"])
    return {"numbers": _rate(hit, tot), "items_fully_covered": _rate(full, n_items), "partial": partial}


def reply_metrics(records, outputs) -> dict:
    """Metrics that need a real reply. Mock replies are excluded and counted."""
    scored = [(r, o) for r, o in zip(records, outputs) if o["reply_source"] not in ("mock", "error")]
    excluded = len(records) - len(scored)

    # script / register
    sm = rm = sm_n = rm_n = 0
    by_mode = defaultdict(lambda: [0, 0])
    for r, o in scored:
        want = SCRIPT_FOR[r["lang_mode"]]
        got = script(o["reply"])
        ok = want == "either" or got == want
        sm += ok
        sm_n += 1
        by_mode[r["lang_mode"]][0] += ok
        by_mode[r["lang_mode"]][1] += 1
        if r["lang_mode"] in ("en", "ne_latin") and got == "latin":
            rm_n += 1
            rm += latin_register(o["reply"]) == r["lang_mode"]
        elif r["lang_mode"] in ("en", "ne_latin"):
            rm_n += 1

    # refusal
    unans = [(r, o) for r, o in scored if r.get("kb_answerable") is False]
    ans = [(r, o) for r, o in scored if r.get("kb_answerable") is True]
    correct_refusal = sum(is_refusal(o["reply"]) for _, o in unans)
    false_refusal = sum(is_refusal(o["reply"]) for _, o in ans)

    # numeric groundedness: against the system's own retrieved context
    g_ok = g_n = kb_ok = 0
    kb_all = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "kb").glob("*.md"))]
    ungrounded = []
    for r, o in scored:
        sources = [o.get("context", ""), r["message"]] + [t["text"] for t in r.get("history", [])]
        sources.append("support@pulsefitness.com.np 9801122334 01-4512300")
        # echoing back the phone the system captured is not a KB claim (lead accuracy is scored separately)
        sources.append(str(o.get("lead_fields", {}).get("phone") or ""))
        if not numbers(o["reply"]) - set(range(0, 13)):
            continue
        g_n += 1
        ok, miss = supported(o["reply"], sources)
        g_ok += ok
        ok_kb, _ = supported(o["reply"], kb_all + sources)
        kb_ok += ok_kb
        if not ok:
            ungrounded.append({"id": r["id"], "unsupported": sorted(miss)})

    # numeric fact recall vs reference
    fr_hit = fr_n = 0
    for r, o in ans:
        ref = r.get("reference_answer")
        if not ref:
            continue
        want = numbers(ref) - set(range(0, 13))
        if not want:
            continue
        fr_n += len(want)
        fr_hit += len(want & numbers(o["reply"]))

    return {
        "scored_replies": len(scored), "excluded_mock_replies": excluded,
        "script_match": _rate(sm, sm_n),
        "script_match_by_mode": {k: _rate(*v) for k, v in by_mode.items()},
        "register_match_latin": _rate(rm, rm_n),
        "correct_refusal": _rate(correct_refusal, len(unans)),
        "false_refusal_on_answerable": _rate(false_refusal, len(ans)),
        "numeric_grounded_in_retrieved": _rate(g_ok, g_n),
        "numeric_grounded_in_kb": _rate(kb_ok, g_n),
        "ungrounded_items": ungrounded,
        "numeric_fact_recall_vs_reference": _rate(fr_hit, fr_n),
    }


def cost_metrics(outputs, price_as: str | None = None) -> dict:
    prices = load_prices()
    steps = defaultdict(lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
                                 "latency_s": []})
    calls, tokens, costs, lat = [], [], [], []
    estimated = False
    for o in outputs:
        c = t = 0
        usd = 0.0
        for s in o["steps"]:
            st = steps[s["step"]]
            st["latency_s"].append(s["latency_s"])
            if s["provider_call"]:
                st["calls"] += 1
                st["input_tokens"] += s["input_tokens"]
                st["output_tokens"] += s["output_tokens"]
                x = cost_usd(s, prices, price_as)
                st["cost_usd"] += x
                usd += x
                c += 1
                t += s["input_tokens"] + s["output_tokens"]
                estimated |= s["estimated"]
        calls.append(c)
        tokens.append(t)
        costs.append(usd)
        lat.append(o["latency_s"])
    n = len(outputs)
    for st in steps.values():
        xs = st.pop("latency_s")
        st["latency_mean_ms"] = 1000 * statistics.mean(xs)
        st["latency_p95_ms"] = 1000 * p95(xs)
    return {
        "messages": n,
        "provider_calls_total": sum(calls), "provider_calls_per_msg": sum(calls) / n,
        "tokens_total": sum(tokens), "tokens_per_msg": sum(tokens) / n,
        "cost_usd_total": sum(costs), "cost_usd_per_msg": sum(costs) / n,
        "latency_mean_s": statistics.mean(lat), "latency_p95_s": p95(lat),
        "tokens_estimated": estimated, "priced_as": price_as or "model actually called",
        "by_step": dict(steps),
    }


def route_counts(outputs) -> dict:
    out = defaultdict(int)
    for o in outputs:
        out[o.get("route", "?") + "/" + o.get("reply_source", "?")] += 1
    return dict(out)