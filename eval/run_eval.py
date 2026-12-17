"""One command eval harness.

    python -m eval.run_eval --mock            # no key: real deterministic metrics, estimated tokens
    python -m eval.run_eval                   # live: needs ANTHROPIC_API_KEY (or OPENAI_API_KEY)
    python -m eval.run_eval --systems engine  # just one system

Runs every system over conversations.jsonl, scores against the ORIGINAL labels
and the CORRECTED labels (eval/label_fixes.json), and writes:

    results/<system>_<mode>_outputs.jsonl   every reply, lead fields, per-step ledger
    results/report_<mode>.json              all metrics, machine-readable
    results/report_<mode>.md                the same, side by side
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import metrics as M  # noqa: E402


def load_records(limit: int = 0) -> list[dict]:
    recs = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return recs[:limit] if limit else recs


def make_system(name: str, mock: bool):
    if name == "baseline":
        from eval.baseline_adapter import BaselineSystem
        return BaselineSystem(mock)
    if name == "engine":
        from engine.pipeline import Engine
        return Engine.create(mock=mock)
    raise ValueError(name)


def _error_output(rid: str, err: Exception, latency: float) -> dict:
    """A failed message is recorded, counted, and excluded from reply metrics; it does not
    stop the run. Lead fields are empty, so it counts as a miss in lead recall."""
    return {"id": rid, "reply": "", "reply_source": "error", "route": "error",
            "error": f"{type(err).__name__}: {err}"[:300],
            "lead_fields": {"name": None, "phone": None, "preferred_branch": None},
            "retrieved": [], "context": "", "steps": [], "provider_calls": 0,
            "latency_s": round(latency, 4)}


def run_system(name: str, records: list[dict], mock: bool, out_path: Path,
               resume: bool = False) -> list[dict]:
    done: dict[str, dict] = {}
    if resume and out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                o = json.loads(line)
                if o.get("reply_source") != "error":  # failed messages are retried
                    done[o["id"]] = o
        print(f"[{name}] resuming: {len(done)} finished results kept", file=sys.stderr, flush=True)
    system = None
    outputs = []
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for i, r in enumerate(records, 1):
            if r["id"] in done:
                o = done[r["id"]]
                tag = "kept"
            else:
                system = system or make_system(name, mock)
                t0 = time.perf_counter()
                try:
                    o = system.handle(r.get("history") or [], r["message"])
                    o["id"] = r["id"]
                    tag = f"calls={o['provider_calls']} {o['latency_s']:.1f}s"
                except Exception as e:  # noqa: BLE001 - one bad call must not lose the run
                    o = _error_output(r["id"], e, time.perf_counter() - t0)
                    tag = f"ERROR {o['error'][:80]}"
            outputs.append(o)
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
            fh.flush()
            # progress goes to stderr so `> report.md` still captures only the report
            print(f"[{name} {i}/{len(records)}] {r['id']} {tag}", file=sys.stderr, flush=True)
    return outputs


def score(records, outputs) -> dict:
    fixed = M.apply_fixes(records)
    return {
        "leads": {"original_labels": M.lead_metrics(records, outputs),
                  "corrected_labels": M.lead_metrics(fixed, outputs)},
        "retrieval": M.retrieval_metrics(records, outputs),
        "context_coverage": {"original_labels": M.context_coverage(records, outputs),
                             "corrected_labels": M.context_coverage(fixed, outputs)},
        "replies": {"original_labels": M.reply_metrics(records, outputs),
                    "corrected_labels": M.reply_metrics(fixed, outputs)},
        "cost": M.cost_metrics(outputs),
        "cost_at_sonnet_rates": M.cost_metrics(outputs, price_as="claude-sonnet-5-5"),
        "routes": M.route_counts(outputs),
    }


def _f(v, pct=True, nd=1):
    if v is None:
        return "n/a"
    return f"{100 * v:.{nd}f}%" if pct else f"{v:.{nd}f}"


def _rate(d):
    return "n/a" if d["value"] is None else f"{100 * d['value']:.1f}% ({d['n']}/{d['of']})"


def render(report: dict, mode: str) -> str:
    systems = list(report)
    L = [f"# Eval report ({mode})", ""]
    if mode == "mock":
        L += ["**Mock run.** No model was called. Deterministic steps (lead capture, retrieval, routing,",
              "templated replies, call counts) are real. Tokens are *estimated* and priced at the model each",
              "pipeline would call. Metrics that need a generated reply are computed only over non-mock",
              "replies (counts shown); for the baseline that is none.", ""]
    hdr = "| Metric | " + " | ".join(systems) + " |"
    sep = "|---|" + "---|" * len(systems)

    L += ["## Budget, cost, latency", "", hdr, sep]
    for label, key, fmt in [("Provider calls / message", "provider_calls_per_msg", lambda v: f"{v:.2f}"),
                            ("Provider calls total", "provider_calls_total", lambda v: f"{v}"),
                            ("Tokens / message" + (" (est.)" if mode == "mock" else ""), "tokens_per_msg", lambda v: f"{v:.0f}"),
                            ("Tokens total", "tokens_total", lambda v: f"{v}"),
                            ("Cost / message, USD (model called)", "cost_usd_per_msg", lambda v: f"{v:.6f}"),
                            ("Cost total, USD (model called)", "cost_usd_total", lambda v: f"{v:.4f}"),
                            ("Latency mean, s", "latency_mean_s", lambda v: f"{v:.3f}"),
                            ("Latency p95, s", "latency_p95_s", lambda v: f"{v:.3f}")]:
        L.append(f"| {label} | " + " | ".join(fmt(report[s]["cost"][key]) for s in systems) + " |")
    L.append("| Cost total, USD (all calls priced as Sonnet 5.5) | " +
             " | ".join(f"{report[s]['cost_at_sonnet_rates']['cost_usd_total']:.4f}" for s in systems) + " |")
    L += ["", "### Per-step attribution", ""]
    for s in systems:
        L += [f"**{s}**", "", "| Step | Calls | In tok | Out tok | USD | mean ms | p95 ms |", "|---|---|---|---|---|---|---|"]
        for step, v in report[s]["cost"]["by_step"].items():
            L.append(f"| {step} | {v['calls']} | {v['input_tokens']} | {v['output_tokens']} | {v['cost_usd']:.5f} | "
                     f"{v['latency_mean_ms']:.2f} | {v['latency_p95_ms']:.2f} |")
        L.append("")
    L += ["Routes: " + "; ".join(f"**{s}** {report[s]['routes']}" for s in systems), ""]
    errs = {s: report[s]["routes"].get("error/error", 0) for s in systems}
    if any(errs.values()):
        L += ["**Failed messages** (provider error or timeout; excluded from reply metrics, counted as misses in "
              "lead recall; rerun with `--resume`): " + "; ".join(f"{s} {n}" for s, n in errs.items()), ""]

    for lab in ("original_labels", "corrected_labels"):
        L += [f"## Lead capture ({lab.replace('_', ' ')})", "",
              "| Field | " + " | ".join(f"{s} P | {s} R | {s} wrong/spurious/missed" for s in systems) + " |",
              "|---|" + "---|---|---|" * len(systems)]
        for f in M.FIELDS:
            cells = []
            for s in systems:
                m = report[s]["leads"][lab][f]
                cells += [_f(m["precision"]), _f(m["recall"]), f"{m['wrong_value']}/{m['spurious']}/{m['missed']}"]
            L.append(f"| {f} | " + " | ".join(cells) + " |")
        L.append("")

    L += ["## Retrieval (gold doc in retrieved set; items with kb_doc_ids)", "", "| lang_mode | " +
          " | ".join(f"{s} hit | {s} doc-recall" for s in systems) + " |", "|---|" + "---|---|" * len(systems)]
    for mode_ in ("en", "ne_deva", "ne_latin", "mixed", "ALL"):
        cells = []
        for s in systems:
            m = report[s]["retrieval"].get(mode_, {})
            cells += [f"{_f(m.get('hit_rate'))} (n={m.get('n', 0)})", _f(m.get("doc_recall"))]
        L.append(f"| {mode_} | " + " | ".join(cells) + " |")
    L.append("")

    L += ["## Context coverage: does the retrieved context contain the reference answer's numbers?", "", hdr, sep]
    for lab in ("original_labels", "corrected_labels"):
        L.append(f"| Reference numbers in context ({lab.split('_')[0]}) | " +
                 " | ".join(_rate(report[s]["context_coverage"][lab]["numbers"]) for s in systems) + " |")
        L.append(f"| Items fully covered ({lab.split('_')[0]}) | " +
                 " | ".join(_rate(report[s]["context_coverage"][lab]["items_fully_covered"]) for s in systems) + " |")
    L.append("| Partially covered (corrected) | " +
             " | ".join(", ".join(report[s]["context_coverage"]["corrected_labels"]["partial"]) or "-" for s in systems) + " |")
    L.append("")

    for lab in ("original_labels", "corrected_labels"):
        L += [f"## Replies ({lab.replace('_', ' ')})", "", hdr, sep]
        rows = [("Scored replies (excl. mock/failed)", lambda r: f"{r['scored_replies']} (excluded {r['excluded_mock_replies']})"),
                ("Script match", lambda r: _rate(r["script_match"])),
                ("Register match (en vs romanized ne, Latin replies)", lambda r: _rate(r["register_match_latin"])),
                ("Correct refusal (kb_answerable=false)", lambda r: _rate(r["correct_refusal"])),
                ("False refusal (kb_answerable=true)", lambda r: _rate(r["false_refusal_on_answerable"])),
                ("Numeric groundedness vs retrieved context", lambda r: _rate(r["numeric_grounded_in_retrieved"])),
                ("Numeric groundedness vs whole KB", lambda r: _rate(r["numeric_grounded_in_kb"])),
                ("Numeric fact recall vs reference", lambda r: _rate(r["numeric_fact_recall_vs_reference"]))]
        for label, fn in rows:
            L.append(f"| {label} | " + " | ".join(fn(report[s]["replies"][lab]) for s in systems) + " |")
        L.append("")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="no provider calls; deterministic metrics are still real")
    ap.add_argument("--systems", default="baseline,engine")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out-dir", default="results")
    ap.add_argument("--resume", action="store_true",
                    help="keep finished results in results/<system>_<mode>_outputs.jsonl; rerun only missing or failed messages")
    args = ap.parse_args()

    mode = "mock" if args.mock else "live"
    records = load_records(args.limit)
    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    report = {}
    for name in args.systems.split(","):
        outputs = run_system(name, records, args.mock, out_dir / f"{name}_{mode}_outputs.jsonl", args.resume)
        report[name] = score(records, outputs)

    (out_dir / f"report_{mode}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    md = render(report, mode)
    (out_dir / f"report_{mode}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()