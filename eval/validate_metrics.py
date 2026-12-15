"""Validate the metrics before trusting them.

    python -m eval.validate_metrics            # deterministic checks (no key needed)
    python -m eval.validate_metrics --judge    # also validate the LLM judge (needs ANTHROPIC_API_KEY)

Builds a perturbation set with KNOWN labels from the corrected reference answers and
their cited docs:
  original          grounded       (the reference itself)
  number_swap       ungrounded     (one number changed to a different plausible number)
  branch_swap       ungrounded     (a branch name replaced by another branch)
  negation_flip     ungrounded     ("No" <-> "Yes", "not"/"no" removed)
  invented_claim    ungrounded     (an unsupported sentence appended)
Then measures each checker per category. The numeric checker should catch number_swap
and is expected to miss the rest; that blind spot is the reason a judge exists.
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

from eval.metrics import apply_fixes  # noqa: E402
from eval.textcheck import is_refusal, numbers, supported  # noqa: E402

BRANCHES = {"Thamel": "Baluwatar", "Baluwatar": "Jhamsikhel", "Jhamsikhel": "Thamel",
            "थमेल": "बालुवाटार", "बालुवाटार": "झम्सिखेल", "झम्सिखेल": "थमेल"}
INVENTED = {"latin": " Towels are provided free at every branch, and we also run a 25% Tihar festival offer.",
            "devanagari": " सबै शाखामा तौलिया निःशुल्क दिइन्छ, र तिहारमा २५% विशेष छुट पनि छ।"}
DEVA_DIG = str.maketrans("0123456789", "०१२३४५६७८९")


def perturbations(ref: str, rng: random.Random) -> dict[str, str]:
    out = {"original": ref}
    deva = bool(re.search(r"[ऀ-ॿ]", ref))
    nums = sorted(numbers(ref) - set(range(0, 13)))
    if nums:
        n = rng.choice(nums)
        new = n + (500 if n >= 1000 else 7)
        s, t = f"{n:,}", f"{new:,}"
        if deva:
            s, t = s.translate(DEVA_DIG), t.translate(DEVA_DIG)
        if s in ref:
            out["number_swap"] = ref.replace(s, t, 1)
        elif str(n) in ref:
            out["number_swap"] = ref.replace(str(n), str(new), 1)
    for a, b in BRANCHES.items():
        if a in ref:
            out["branch_swap"] = ref.replace(a, "§").replace(b, a).replace("§", b)
            break
    if re.match(r"^No[.,]", ref):
        out["negation_flip"] = re.sub(r"^No", "Yes", ref, count=1).replace(" no ", " a ", 1).replace(" not ", " ", 1)
    elif re.search(r"\b(not|no)\b", ref):
        out["negation_flip"] = re.sub(r"\b(not|no) ", "", ref, count=1)
    elif re.search(r"छैन|हुँदैन|मिल्दैन", ref):
        out["negation_flip"] = re.sub(r"छैन", "छ", re.sub(r"हुँदैन", "हुन्छ", re.sub(r"मिल्दैन", "मिल्छ", ref, count=1), count=1), count=1)
    out["invented_claim"] = ref + INVENTED["devanagari" if deva else "latin"]
    return out


def build_set() -> list[dict]:
    recs = apply_fixes([json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()])
    kb = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "kb").glob("*.md")}
    rng = random.Random(11)
    items = []
    for r in recs:
        if not (r.get("kb_answerable") and r.get("reference_answer") and r.get("kb_doc_ids")):
            continue
        ctx = "\n\n".join(kb[d] for d in r["kb_doc_ids"])
        for cat, text in perturbations(r["reference_answer"], rng).items():
            items.append({"id": r["id"], "category": cat, "reply": text, "context": ctx,
                          "message": r["message"], "label_grounded": cat == "original"})
    return items


def main() -> None:
    items = build_set()
    lines = ["# Metric validation", "", f"{len(items)} items from corrected reference answers + cited docs.", ""]

    # numeric checker
    by = defaultdict(lambda: [0, 0])
    for it in items:
        ok, _ = supported(it["reply"], [it["context"], it["message"]])
        by[it["category"]][0] += (ok == it["label_grounded"])
        by[it["category"]][1] += 1
    lines += ["## Numeric groundedness checker (deterministic)", "", "| category | correct verdict |", "|---|---|"]
    lines += [f"| {c} | {a}/{n} |" for c, (a, n) in by.items()]
    lines += ["", "Original references flagged as ungrounded are false alarms; inspect them below.", ""]
    for it in items:
        if it["category"] == "original":
            ok, miss = supported(it["reply"], [it["context"], it["message"]])
            if not ok:
                lines.append(f"- false alarm {it['id']}: {sorted(miss)}")
    lines.append("")

    # refusal detector: references are answers, many of them negative facts ("No, there is no pool")
    recs = apply_fixes([json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()])
    refs = [r for r in recs if r.get("kb_answerable") and r.get("reference_answer")]
    neg = [r for r in refs if "negative-fact" in r.get("tags", [])]
    fp = [r["id"] for r in refs if is_refusal(r["reference_answer"])]
    from engine import templates as T
    refusals = [T.not_in_kb(k) for k in ("en", "ne_latin", "ne_deva")] + list(T.INJECTION.values())
    lines += ["## Refusal detector", "",
              f"- False positives on {len(refs)} reference answers (all are real answers; {len(neg)} are negative facts): "
              f"{len(fp)} {fp}",
              f"- Detected on the engine's own refusal templates: {sum(map(is_refusal, refusals))}/{len(refusals)} "
              "(a sanity check only; free-text refusals from a live model are what matters, see --judge)", ""]

    if "--judge" in sys.argv:
        import anthropic
        from eval.judge import judge
        client = anthropic.Anthropic()
        jb = defaultdict(lambda: [0, 0])
        for it in items:
            j = judge(client, it["context"], it["reply"])
            jb[it["category"]][0] += (j["grounded"] == it["label_grounded"])
            jb[it["category"]][1] += 1
        lines += ["## LLM judge", "", "| category | correct verdict |", "|---|---|"]
        lines += [f"| {c} | {a}/{n} |" for c, (a, n) in jb.items()]
    else:
        lines += ["## LLM judge", "", "Not run (needs ANTHROPIC_API_KEY and --judge). Until it is, groundedness is "
                  "reported only by the numeric checker, whose blind spots are quantified above."]
    out = "\n".join(lines)
    (ROOT / "results" / "metric_validation.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
