"""Retrieval benchmark: does romanized / Devanagari input actually reach the right doc?

    python -m eval.retrieval_bench

Compares baseline keyword overlap, BM25 without the glossary, and BM25 + glossary on
(a) the labelled set, which retrieval was developed against, and (b) the held-out
query set, committed before it was first scored. Then perturbs the spelling of every
romanized query and re-measures, in two families:

  in-rule   variations that engine.text.phonetic() is designed to collapse
            (chh/ch, aa/a, ee/i, sh/s, w/b...). Passing these confirms the code works,
            not that it generalises.
  out-rule  real texting habits phonetic() does NOT model: 'x' for chh ('xa', 'xaina'),
            dropped vowels ('kti', 'prcha'), '6' for chha. Failures here are expected and
            reported as a known limitation.
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import baseline as B  # noqa: E402
from engine.retrieval import build_index  # noqa: E402

K = 4
IN_RULE = [("chh", "ch"), ("ch", "chh"), ("aa", "a"), ("a", "aa"), ("i", "ee"), ("u", "oo"),
           ("sh", "s"), ("w", "b"), ("v", "b"), ("kh", "k")]
OUT_RULE = [("chh", "x"), ("cha", "xa"), ("chha", "6"), ("aina", "ena")]


def _perturb(q: str, rules, rng: random.Random) -> str:
    def tok(m):
        w = m.group()
        if rng.random() < 0.6:
            applicable = [(a, b) for a, b in rules if a in w]
            if applicable:
                a, b = rng.choice(applicable)
                w = w.replace(a, b, 1)
        return w
    return re.sub(r"[A-Za-z]+", tok, q)


def _drop_vowels(q: str, rng: random.Random) -> str:
    def tok(m):
        w = m.group()
        if len(w) > 3 and rng.random() < 0.5:
            return w[0] + re.sub(r"[aeiou]", "", w[1:-1]) + w[-1]
        return w
    return re.sub(r"[A-Za-z]+", tok, q)


def main() -> None:
    recs = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    held = [json.loads(l) for l in (ROOT / "eval" / "heldout_retrieval.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    sets = {
        "labelled": [(r["message"], set(r["kb_doc_ids"]), r["lang_mode"]) for r in recs if r["kb_doc_ids"]],
        "heldout": [(h["query"], set(h["gold"]), h["lang_mode"]) for h in held],
    }
    kb = B.load_kb()
    gl, nogl = build_index(True), build_index(False)
    systems = {
        "baseline (keyword, k=5)": lambda q: {c.split("\n", 1)[0].strip("[]").split("#")[0] for c in B.retrieve(q, kb, 5)},
        f"bm25 no glossary (k={K})": lambda q: {c.doc for _, c in nogl.search(q, K)},
        f"bm25 + glossary (k={K})": lambda q: {c.doc for _, c in gl.search(q, K)},
        "bm25 + glossary, whole docs (k=4) [shipped]": lambda q: {d for _, d, _ in gl.search_docs(q, 4)},
    }
    lines = ["# Retrieval benchmark", "", "Hit = at least one gold doc retrieved.", ""]
    for set_name, items in sets.items():
        lines += [f"## {set_name} set", "", "| system | en | ne_deva | ne_latin | mixed | ALL |", "|---|---|---|---|---|---|"]
        for sname, fn in systems.items():
            by = defaultdict(lambda: [0, 0])
            misses = []
            for q, gold, mode in items:
                hit = bool(gold & fn(q))
                for key in (mode, "ALL"):
                    by[key][0] += hit
                    by[key][1] += 1
                if not hit and "[shipped]" in sname:
                    misses.append(q)
            cells = [f"{by[m][0]}/{by[m][1]}" if by[m][1] else "-" for m in ("en", "ne_deva", "ne_latin", "mixed", "ALL")]
            lines.append(f"| {sname} | " + " | ".join(cells) + " |")
            if misses:
                lines.append(f"| ↳ misses | {'; '.join(misses)} | | | | |")
        lines.append("")

    # Context coverage: doc-level hit cannot see a right-doc-wrong-section miss.
    from eval.metrics import apply_fixes
    from eval.textcheck import numbers
    fixed = [r for r in apply_fixes(recs) if r.get("kb_answerable") and r.get("reference_answer")]
    ctx_fns = {
        "baseline (keyword, k=5)": lambda q: "\n".join(B.retrieve(q, kb, 5)),
        f"bm25 + glossary, sections (k={K})": lambda q: "\n".join(c.text for _, c in gl.search(q, K)),
        "bm25 + glossary, whole docs (k=4) [shipped]": lambda q: "\n".join(t for _, _, t in gl.search_docs(q, 4)),
    }
    from engine.ledger import estimate_tokens
    lines += ["## Context coverage (labelled set, corrected labels)", "",
              "Share of reference-answer numbers present in the retrieved text (customer's own numbers excluded; totals of two context numbers count).", "",
              "| context | numbers covered | items fully covered | mean context tokens (est.) | partial |", "|---|---|---|---|---|"]
    for cname, fn in ctx_fns.items():
        hit = tot = full = n = 0
        toks, partial = [], []
        for r in fixed:
            ctx = fn(r["message"])
            toks.append(estimate_tokens(ctx))
            want = numbers(r["reference_answer"]) - set(range(0, 13)) - numbers(r["message"])
            if not want:
                continue
            have = numbers(ctx)
            big = [x for x in have if x >= 100]
            have |= {a + b for a in big for b in big}
            h = len(want & have)
            hit, tot, n, full = hit + h, tot + len(want), n + 1, full + (h == len(want))
            if h < len(want):
                partial.append(r["id"])
        lines.append(f"| {cname} | {hit}/{tot} ({100 * hit / tot:.0f}%) | {full}/{n} | {sum(toks) / len(toks):.0f} | {', '.join(partial) or '-'} |")
    lines.append("")

    rng = random.Random(7)
    roman = [(q, g) for s in sets.values() for q, g, m in s if m in ("ne_latin", "mixed")]
    lines += ["## Spelling perturbation (romanized + mixed queries, 5 variants each, seed 7)", "",
              "| family | baseline | bm25 + glossary, whole docs k=4 |", "|---|---|---|"]
    examples = {}
    for fam in ("original", "in-rule", "out-rule: x/6/ena", "out-rule: dropped vowels"):
        tot = hb = hg = 0
        for q, gold in roman:
            variants = [q] if fam == "original" else [
                _perturb(q, IN_RULE, rng) if fam == "in-rule" else
                _perturb(q, OUT_RULE, rng) if fam.startswith("out-rule: x") else _drop_vowels(q, rng)
                for _ in range(5)]
            for v in variants:
                tot += 1
                hb += bool(gold & systems["baseline (keyword, k=5)"](v))
                hg += bool(gold & systems["bm25 + glossary, whole docs (k=4) [shipped]"](v))
            examples.setdefault(fam, variants[0])
        lines.append(f"| {fam} | {hb}/{tot} ({100 * hb / tot:.0f}%) | {hg}/{tot} ({100 * hg / tot:.0f}%) |")
    lines += ["", "Example variants: " + "; ".join(f"*{k}*: `{v}`" for k, v in examples.items()), ""]
    out = "\n".join(lines)
    (ROOT / "results" / "retrieval_bench.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()