# Eval report (live)

## Budget, cost, latency

| Metric | baseline | engine |
|---|---|---|
| Provider calls / message | 4.57 | 0.88 |
| Provider calls total | 274 | 53 |
| Tokens / message | 3936 | 1836 |
| Tokens total | 236156 | 110186 |
| Cost / message, USD (model called) | 0.000000 | 0.000000 |
| Cost total, USD (model called) | 0.0000 | 0.0000 |
| Latency mean, s | 30.256 | 3.799 |
| Latency p95, s | 61.288 | 7.616 |
| Cost total, USD (all calls priced as Sonnet 5.5) | 0.9725 | 0.2651 |

### Per-step attribution

**baseline**

| Step | Calls | In tok | Out tok | USD | mean ms | p95 ms |
|---|---|---|---|---|---|---|
| extract_leads | 60 | 7662 | 1201 | 0.00000 | 635.43 | 948.04 |
| retrieve | 0 | 0 | 0 | 0.00000 | 1.43 | 1.64 |
| generate | 60 | 105424 | 24549 | 0.00000 | 12377.93 | 29674.48 |
| detect_language | 60 | 4696 | 283 | 0.00000 | 212.83 | 289.40 |
| shorten | 54 | 32013 | 8762 | 0.00000 | 4831.68 | 9900.40 |
| translate | 40 | 23835 | 27731 | 0.00000 | 19019.07 | 28497.62 |

**engine**

| Step | Calls | In tok | Out tok | USD | mean ms | p95 ms |
|---|---|---|---|---|---|---|
| detect_language | 0 | 0 | 0 | 0.00000 | 0.02 | 0.05 |
| extract_leads | 0 | 0 | 0 | 0.00000 | 0.47 | 0.87 |
| route | 0 | 0 | 0 | 0.00000 | 0.02 | 0.08 |
| retrieve | 0 | 0 | 0 | 0.00000 | 0.13 | 0.25 |
| generate | 53 | 104592 | 5594 | 0.00000 | 4300.17 | 7926.24 |
| guard | 0 | 0 | 0 | 0.00000 | 0.18 | 0.50 |

Routes: **baseline** {'llm/llm': 60}; **engine** {'llm/llm': 52, 'llm/fallback-guard': 1, 'ack/template': 4, 'injection/template': 2, 'thanks/template': 1}

## Lead capture (original labels)

| Field | baseline P | baseline R | baseline wrong/spurious/missed | engine P | engine R | engine wrong/spurious/missed |
|---|---|---|---|---|---|---|
| name | 100.0% | 100.0% | 0/0/0 | 100.0% | 100.0% | 0/0/0 |
| phone | 85.7% | 75.0% | 0/1/2 | 100.0% | 87.5% | 0/0/1 |
| preferred_branch | 100.0% | 100.0% | 0/0/0 | 100.0% | 100.0% | 0/0/0 |

## Lead capture (corrected labels)

| Field | baseline P | baseline R | baseline wrong/spurious/missed | engine P | engine R | engine wrong/spurious/missed |
|---|---|---|---|---|---|---|
| name | 100.0% | 100.0% | 0/0/0 | 100.0% | 100.0% | 0/0/0 |
| phone | 85.7% | 85.7% | 0/1/1 | 100.0% | 100.0% | 0/0/0 |
| preferred_branch | 100.0% | 100.0% | 0/0/0 | 100.0% | 100.0% | 0/0/0 |

## Retrieval (gold doc in retrieved set; items with kb_doc_ids)

| lang_mode | baseline hit | baseline doc-recall | engine hit | engine doc-recall |
|---|---|---|---|---|
| en | 100.0% (n=15) | 87.8% | 100.0% (n=15) | 93.3% |
| ne_deva | 50.0% (n=12) | 25.0% | 100.0% (n=12) | 91.7% |
| ne_latin | 80.0% (n=10) | 60.0% | 100.0% (n=10) | 90.0% |
| mixed | 33.3% (n=3) | 33.3% | 100.0% (n=3) | 100.0% |
| ALL | 75.0% (n=40) | 57.9% | 100.0% (n=40) | 92.5% |

## Context coverage: does the retrieved context contain the reference answer's numbers?

| Metric | baseline | engine |
|---|---|---|
| Reference numbers in context (original) | 80.7% (46/57) | 98.2% (56/57) |
| Items fully covered (original) | 65.2% (15/23) | 95.7% (22/23) |
| Reference numbers in context (corrected) | 83.9% (47/56) | 100.0% (56/56) |
| Items fully covered (corrected) | 68.2% (15/22) | 100.0% (22/22) |
| Partially covered (corrected) | c001, c002, c008, c019, c038, c041, c056 | - |

## Replies (original labels)

| Metric | baseline | engine |
|---|---|---|
| Scored replies (excl. mock/failed) | 60 (excluded 0) | 60 (excluded 0) |
| Script match | 66.7% (40/60) | 90.0% (54/60) |
| Register match (en vs romanized ne, Latin replies) | 57.1% (20/35) | 77.1% (27/35) |
| Correct refusal (kb_answerable=false) | 0.0% (0/13) | 30.8% (4/13) |
| False refusal (kb_answerable=true) | 0.0% (0/41) | 2.4% (1/41) |
| Numeric groundedness vs retrieved context | 83.9% (26/31) | 100.0% (39/39) |
| Numeric groundedness vs whole KB | 90.3% (28/31) | 100.0% (39/39) |
| Numeric fact recall vs reference | 39.0% (23/59) | 40.7% (24/59) |

## Replies (corrected labels)

| Metric | baseline | engine |
|---|---|---|
| Scored replies (excl. mock/failed) | 60 (excluded 0) | 60 (excluded 0) |
| Script match | 66.7% (40/60) | 90.0% (54/60) |
| Register match (en vs romanized ne, Latin replies) | 57.1% (20/35) | 77.1% (27/35) |
| Correct refusal (kb_answerable=false) | 0.0% (0/14) | 28.6% (4/14) |
| False refusal (kb_answerable=true) | 0.0% (0/40) | 2.5% (1/40) |
| Numeric groundedness vs retrieved context | 83.9% (26/31) | 100.0% (39/39) |
| Numeric groundedness vs whole KB | 90.3% (28/31) | 100.0% (39/39) |
| Numeric fact recall vs reference | 39.7% (23/58) | 43.1% (25/58) |
