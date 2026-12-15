# NOTES: Pulse Fitness reply engine

**Status.** No provider key was available where I built this. Every number below is from `--mock`: deterministic steps (lead capture, language detection, retrieval, routing, templated replies, call counts) are real; tokens are *estimated*; reply-quality metrics cover only replies no model wrote. Live numbers are one command away (`ANTHROPIC_API_KEY=… python -m eval.run_eval`), and I would want them before claiming the generation step beats the baseline.

```
python -m eval.run_eval --mock     # both systems, original + corrected labels -> results/report_mock.md
python -m eval.retrieval_bench     # labelled vs held-out vs spelling perturbations
python -m eval.validate_metrics    # tests the metrics themselves (--judge when live)
python -m eval.audit_labels ; python -m unittest discover tests
```

## Results (mock)

| | baseline | engine |
|---|---|---|
| Provider calls / message | 4.00 | **0.88** |
| Tokens / message (est.) | 1,919 | 1,433 |
| Cost, 60 msgs (model called) | $0.305 (Sonnet 5.5) | **$0.0099** (Haiku 5.5) |
| Cost, 60 msgs, both at Sonnet prices | $0.305 | $0.199 |
| Retrieval hit, labelled (n=40) | 30/40 (Devanagari 6/12) | 40/40 |
| Retrieval hit, **held-out** (n=45) | 33/45 (Devanagari 8/15) | **42/45** (Devanagari 14/15) |
| Lead P/R (corrected): name, phone, branch | needs a live model | 100/100 on all three |

Pipeline design saves 35% at equal prices; routing generation to Haiku is the other ~20×. The baseline mock *undercounts*: its fake language detector calls romanized Nepali "english", while a real model says "nepali" and adds a translate call that turns a romanized customer's reply into Devanagari.

## What I did not use a model for

1. **Language detection** (baseline: 1 call). Devanagari ratio plus a romanized-Nepali grammar-word list. 60/60 agreement with `lang_mode`; −60 calls.
2. **Lead extraction** (baseline: 1 call at temperature 0.7). Regex over normalised text: Devanagari numerals, digits as English/romanized/Devanagari words, separators, emoji, +977. Each number must pass the profile rule (97/98 mobile, 01 landline) and is rejected after ID cues (order, PAN, invoice), if it is a business number, or if it echoes a bot turn. Two candidates give nothing. Result: 100% P/R on all fields. I wrote it after seeing the data, so `tests/` holds 11 groups of unseen cases, many where the right answer is "capture nothing". The reply echoes the number back so the customer can correct it.
3. **Translate and shorten** (up to 2 calls). Gone. One call writes in the customer's register; length is prompt-limited, with a deterministic sentence-boundary trim at 480 chars.
4. **Retrieval** (0 calls). Section chunks + BM25 + a per-tenant concept glossary (`config/glossary.json`) mapping English, romanized and Devanagari forms to one tag, applied to chunks and queries alike. Held out: 42/45 against 33/45 for both baseline and plain BM25, so the glossary is the gain. k=4 is the knee (k=3: 39/45; k=5: no gain). Keeping one language twin per doc changed hit rate by 0 and tokens by 1.5%, so I dropped it.
5. **Routing.** 7/60 messages need no model: injection, lead-only turns and thank-yous get fixed replies built from `kb/25-contact.md`. A turn with no "?" but a KB topic still goes to the model.
6. **Number guard.** Every number in a generated reply must be in the retrieved context, the conversation, or a sum of two context numbers (8,500 + 500); otherwise the reply becomes "I don't have that information". This enforces "no invented prices".

What remains is one generation call: temperature 0, JSON `{answerable, reply}`, last 2 turns of history. Indexing makes **no provider calls**: 32 ms at startup; the glossary is reviewed config, re-checked when the KB changes.

## Flaws in the labelled data

Fixed in `eval/label_fixes.json` (an overlay); every metric is reported on both label sets.
- **c041:** reference prices Plus at NPR 4,500; the KB, c001 and c021 all say 5,200. The strict number audit found it; the lenient one missed it because 4,500 = 3,500 + 1,000.
- **c030:** "you have 42 days left" is labelled answerable with no cited doc: a rewarded hallucinated account lookup. Relabelled unanswerable.
- **c059:** reference says all five days of Dashain are closed; kb/03 says the first day only. Found by manual side-by-side review, not by any tool.
- **c009:** an "Order id" (7781920334) labelled as the phone. It fails the profile's phone rule, and the label rewards the wrong-number error.
- Minor: c016's reference uses a fee from a doc it doesn't cite. The profile says support runs Sun–Fri, kb/25 says Mon–Fri (I followed the KB). kb/03 says Ghatasthapana is a normal day, yet it *is* Dashain's first day: ask the business.

## Requirements I would push back on

- **Script match is insufficient.** An English reply to a romanized customer passes. I added register match. `mixed` items ("either") cannot fail.
- **A 300-char cap enforced by a second call** is the wrong tool: 5/41 *gold* answers exceed it, and they are the refund, freeze and corporate answers, where a dropped condition costs money.
- **Judges must be validated first.** `validate_metrics.py` makes 137 items with known labels (number swap, branch swap, negation flip, invented claim) from the references. The numeric checker catches 16/22 number swaps (misses land on another valid number, e.g. 1,000 + 500 = the 1,500 transfer fee), 31/40 invented claims, 0/18 branch swaps and 0/17 negations, with 1/40 false alarms. The refusal detector has 0 false positives on 40 real answers, 13 of them negative facts. The judge (Sonnet 5.5, not the engine's model) runs on the same set first. **Not yet run: no key.**

## Where it breaks

- Romanized text with dropped vowels (`mmbrshp kati prcha`): 79% retrieval hit (baseline 61%). Held-out misses (`owns`, `12 year old`, `रोक्न`) are glossary gaps, left unfixed to keep the set clean.
- The glossary is manual per tenant; at scale a model drafts it offline and a person reviews.
- The number guard is blind to wrong branches and flipped negations; only the paid judge catches them.
- anthropic SDK 2.x removed `temperature`, so on it the engine cannot pin temperature 0 and the baseline's 0.7 is not applied; both run at the API default (`engine.llm.anthropic_create` drops the argument). Run-to-run variance in live numbers is therefore unmeasured.
- Names need an explicit cue; "Ram here" is missed by design. Branch follows the label convention that a single mention counts as a preference, which I would confirm with the business.

## With another week

1. Live run, validated judge, and per-item diffs against the baseline on refusal, register and groundedness.
2. ~300 items with real romanized noise, plus a test split nobody tunes on.
3. Model-drafted glossaries per tenant, with a coverage report against KB vocabulary.
4. An embedding fallback only when the top BM25 score is low (about 0.1 extra calls per message), kept only if it pays.
