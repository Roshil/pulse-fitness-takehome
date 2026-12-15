# NOTES: Pulse Fitness reply engine

**Read this first.** No provider key was available where I built this, so every number below comes from a `--mock` run unless marked otherwise. The deterministic steps (lead capture, language detection, retrieval, routing, templated replies, call counts) are measured for real. Tokens are *estimated*, and reply-quality metrics are only computed on replies a model didn't write. The harness is complete; live numbers take one command (`ANTHROPIC_API_KEY=… python -m eval.run_eval`). I'd want those numbers before claiming the generation step beats the baseline.

```
python -m eval.run_eval --mock      # both systems, both label sets -> results/report_mock.md
python -m eval.retrieval_bench      # retrieval: labelled vs held-out vs spelling perturbations
python -m eval.validate_metrics     # validates the metrics themselves (add --judge when live)
python -m eval.audit_labels         # label audit -> results/label_audit.txt
python -m unittest discover tests
```

## Results (mock run, from `results/`)

| | baseline | engine |
|---|---|---|
| Provider calls / message | 4.00 (240 total) | **0.88** (53 total) |
| Tokens / message (est.) | 1,919 | 1,433 |
| Cost, 60 messages (model actually called) | $0.305 (Sonnet 5.5) | **$0.0099** (Haiku 5.5) |
| Cost, 60 messages, both priced as Sonnet 5.5 | $0.305 | $0.199 |
| Retrieval hit, labelled set (n=40) | 30/40 (Devanagari 6/12) | 40/40 (Devanagari 12/12) |
| Retrieval hit, **held-out** set (n=45) | 33/45 (Devanagari 8/15) | **42/45** (Devanagari 14/15) |
| Lead P/R, corrected labels: name / phone / branch | not measurable in mock (model step) | 100/100, 100/100, 100/100 |
| Deterministic step latency (p95) | n/a | extract 0.45 ms, retrieve 0.10 ms |

Cost comes apart into two pieces: pipeline design is 35% cheaper at equal model prices, and routing generation to Haiku 5.5 accounts for the other ~20×. The baseline mock *undercounts* calls: its mock language detector labels romanized Nepali "english". A real model says "nepali" and fires a translate call that turns a romanized customer's reply into Devanagari. Latency in a mock run is meaningless; per-step latency in a live run comes from the same ledger.

## What I deliberately did not use a model for, and the numbers behind it

1. **Language/script detection** (baseline: 1 call/message). Devanagari character ratio plus a romanized-Nepali grammar-word list. It agrees with `lang_mode` on 60/60 labelled items and on all 5 independent unit cases. That removes 60 calls.
2. **Lead extraction** (baseline: 1 call/message, `temperature=0.7`). Regex plus normalisation: Devanagari numerals, digits spelled out in English, romanized and Devanagari words, separators and emoji, `+977`. Every number is validated against the profile's rule (97/98 mobile or 01 landline) and rejected if it is an ID (order, PAN, invoice), a business number, or an echo of a bot turn. Two candidate numbers yield nothing; the customer is asked instead. Result: 100% precision, 100% recall on all three fields (corrected labels). The extractor was written after reading the data, so 11 unit-test groups (`tests/`) probe it with cases that aren't in the set, including "capture nothing" cases. Replies echo the captured number back so a customer can correct it.
3. **Translation and shortening** (baseline: up to 2 calls). Removed. The single call writes directly in the customer's register, and length comes from the prompt plus a deterministic sentence-boundary trim at 480 chars.
4. **Retrieval** (no embedding calls). Section chunks, BM25, and a per-tenant concept glossary (`config/glossary.json`) applied to chunks and queries alike, so `sauna thamel ma cha ki chhaina?` reaches the English amenities table. Held out, it scores 42/45 against 33/45 for the baseline and 33/45 for BM25 alone; the gain is the glossary. k=4 is the knee: k=3 drops to 39/45, k=5 adds nothing. I tried keeping only one language twin per doc; contexts shrank ~1.5% at k=4 with identical hit rate, so I dropped it.
5. **Routing** (7/60 messages need no model). Prompt injection, lead-only turns and thank-yous get fixed replies built only from `kb/25-contact.md`. A turn with no question mark but a KB topic ("I'm looking at a corporate plan for 30 staff") still goes to the model.
6. **Groundedness enforcement.** Every number in a generated reply must come from the retrieved context, the conversation, or a sum of two context numbers (8,500 + 500 = 9,000). Otherwise the reply becomes the "I don't have that information" template. That is the mechanism behind "does not invent prices".

The only model call left is generation: one call, temperature 0, JSON output `{answerable, reply}`, last 2 history turns instead of the full history. One-off indexing involves **no provider calls**: the index builds in 32 ms at startup, and the glossary is reviewed config, re-checked whenever the KB changes.

## Flaws in the labelled data (fixed as an overlay; every metric is reported on both label sets)

- **c041:** the reference says Plus costs NPR **4,500**/month. The KB says 5,200, and c001/c021 ask the same question and are labelled 5,200. A grader using this reference rewards an invented price. *Found by* the strict number audit. The lenient check, which allows derived totals, misses it because 4,500 = 3,500 + 1,000.
- **c030:** labelled answerable, with reference "42 days left on your membership" and no cited doc. This is an account lookup the KB cannot answer, and the label rewards a hallucination. Changed to unanswerable.
- **c059:** the reference says branches close all five days of Dashain; kb/03 says the first day only. Found in a manual side-by-side review; no automated check caught it.
- **c009:** expects phone `7781920334`, which the customer calls an "Order id" and which fails the profile's phone rule. Labelling it a lead rewards exactly the wrong-number error the task warns about.
- Smaller: c016 cites only doc 24 but its reference uses the registration fee from doc 04. The business profile says escalation hours are "Sun–Fri" while kb/25 says the landline runs Mon–Fri; I followed the KB. kb/03 says branches close "the first day of Dashain (Ghatasthapana is a normal day)", but Ghatasthapana *is* the first day of Dashain. That needs the business to clarify.

## Requirements I'd push back on

- **Script match is not enough.** An English reply to a romanized-Nepali customer passes the script check. I added *register match* (romanized Nepali vs English for Latin replies). `mixed` items expect "either", so they can't fail at all.
- **A 300-character cap enforced by a second model call** is the wrong tool. 5 of 41 *gold* answers exceed 300 characters, and they are the policy-heavy ones (refund, freeze, corporate terms) where dropping a condition costs the customer money.
- **Groundedness needs a judge, but an unvalidated judge is worse than none.** `validate_metrics.py` builds 137 items with known labels from the references: number swaps, branch swaps, negation flips and invented claims. The numeric checker catches 16/22 number swaps; the misses land on another valid KB number, e.g. 1,000 + 500 = 1,500 (the transfer fee). It catches 0/18 branch swaps and 0/17 negation flips, catches 31/40 invented claims, and raises one false alarm on the 40 originals (c016, a citation gap). The refusal detector raises no false alarms on 40 real answers, 13 of them "No, we don't have X". The judge (`--judge`, Sonnet 5.5, a different model from the engine) runs on the same set before its numbers count. **Not yet run: no key.**

## Where this breaks

- Romanized text with dropped vowels (`mmbrshp kati prcha`): retrieval falls to 79% (baseline 61%). Held-out misses: "Who owns the company" (`owns` ≠ `owner`), "12 year old", and `रोक्न` ("stop" = freeze) — none are in the glossary. I left them unfixed to keep the held-out set clean.
- The glossary is per-tenant manual work. With 1,000 tenants it has to be drafted by a model offline and reviewed.
- The number guard cannot see wrong branches or flipped negations (measured above). Only the judge covers those, and it costs money.
- Names: only explicit cues ("my name is", "mero naam … ho", "मेरो नाम", "I'm X" with a capitalised name). "Ram here" gets missed, by design.
- `preferred_branch` follows the label convention that any single branch mention counts as a preference. Asking about Thamel parking is not really a preference, and I'd confirm that rule with the business.
- No persistent conversation store; lead state is rebuilt from history each turn.

## With another week

1. Run live, validate the judge, and report groundedness, refusal and register on real replies, with a per-item diff against the baseline.
2. Grow the eval set to around 300 items with real romanized spelling noise, and build a separate test split nobody tunes on.
3. Generate the glossary per tenant with a model offline, plus a coverage report against KB vocabulary.
4. An optional embedding fallback, called only when the top BM25 score is low, to fix vowel-dropped text at roughly 0.1 extra calls per message, then measure whether it pays for itself.
5. Prompt caching once the system prompt plus a stable KB prefix passes the cache minimum.
