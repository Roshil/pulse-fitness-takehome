# Eval report (mock)

**Mock run.** No model was called. Deterministic steps (lead capture, retrieval, routing,
templated replies, call counts) are real. Tokens are *estimated* and priced at the model each
pipeline would call. Metrics that need a generated reply are computed only over non-mock
replies (counts shown); for the baseline that is none.

## Budget, cost, latency

| Metric | baseline | engine |
|---|---|---|
| Provider calls / message | 4.00 | 0.88 |
| Provider calls total | 240 | 53 |
| Tokens / message (est.) | 1919 | 1433 |
| Tokens total | 115157 | 85977 |
| Cost / message, USD (model called) | 0.005087 | 0.000166 |
| Cost total, USD (model called) | 0.3052 | 0.0099 |
| Latency mean, s | 0.001 | 0.001 |
| Latency p95, s | 0.001 | 0.001 |
| Cost total, USD (all calls priced as Sonnet 5.5) | 0.3052 | 0.1987 |

### Per-step attribution

**baseline**

| Step | Calls | In tok | Out tok | USD | mean ms | p95 ms |
|---|---|---|---|---|---|---|
| extract_leads | 60 | 6614 | 1080 | 0.02403 | 0.02 | 0.03 |
| retrieve | 0 | 0 | 0 | 0.00000 | 0.81 | 1.02 |
| generate | 60 | 88565 | 5760 | 0.23473 | 0.21 | 0.28 |
| detect_language | 60 | 3373 | 120 | 0.00795 | 0.01 | 0.01 |
| shorten | 35 | 4270 | 1400 | 0.02254 | 0.03 | 0.04 |
| translate | 25 | 2975 | 1000 | 0.01595 | 0.03 | 0.05 |

**engine**

| Step | Calls | In tok | Out tok | USD | mean ms | p95 ms |
|---|---|---|---|---|---|---|
| detect_language | 0 | 0 | 0 | 0.00000 | 0.01 | 0.01 |
| extract_leads | 0 | 0 | 0 | 0.00000 | 0.25 | 0.45 |
| route | 0 | 0 | 0 | 0.00000 | 0.01 | 0.05 |
| retrieve | 0 | 0 | 0 | 0.00000 | 0.07 | 0.10 |
| generate | 53 | 82638 | 3339 | 0.00993 | 0.20 | 0.30 |
| guard | 0 | 0 | 0 | 0.00000 | 0.01 | 0.02 |

Routes: **baseline** {'llm/mock': 60}; **engine** {'llm/mock': 53, 'ack/template': 4, 'injection/template': 2, 'thanks/template': 1}

## Lead capture (original labels)

| Field | baseline P | baseline R | baseline wrong/spurious/missed | engine P | engine R | engine wrong/spurious/missed |
|---|---|---|---|---|---|---|
| name | n/a | 0.0% | 0/0/7 | 100.0% | 100.0% | 0/0/0 |
| phone | n/a | 0.0% | 0/0/8 | 100.0% | 87.5% | 0/0/1 |
| preferred_branch | n/a | 0.0% | 0/0/14 | 100.0% | 100.0% | 0/0/0 |

## Lead capture (corrected labels)

| Field | baseline P | baseline R | baseline wrong/spurious/missed | engine P | engine R | engine wrong/spurious/missed |
|---|---|---|---|---|---|---|
| name | n/a | 0.0% | 0/0/7 | 100.0% | 100.0% | 0/0/0 |
| phone | n/a | 0.0% | 0/0/7 | 100.0% | 100.0% | 0/0/0 |
| preferred_branch | n/a | 0.0% | 0/0/14 | 100.0% | 100.0% | 0/0/0 |

## Retrieval (gold doc in retrieved set; items with kb_doc_ids)

| lang_mode | baseline hit | baseline doc-recall | engine hit | engine doc-recall |
|---|---|---|---|---|
| en | 100.0% (n=15) | 87.8% | 100.0% (n=15) | 93.3% |
| ne_deva | 50.0% (n=12) | 25.0% | 100.0% (n=12) | 91.7% |
| ne_latin | 80.0% (n=10) | 60.0% | 100.0% (n=10) | 90.0% |
| mixed | 33.3% (n=3) | 33.3% | 100.0% (n=3) | 100.0% |
| ALL | 75.0% (n=40) | 57.9% | 100.0% (n=40) | 92.5% |

## Replies (original labels)

| Metric | baseline | engine |
|---|---|---|
| Scored replies (non-mock) | 0 (excluded 60) | 7 (excluded 53) |
| Script match | n/a | 100.0% (7/7) |
| Register match (en vs romanized ne, Latin replies) | n/a | 100.0% (3/3) |
| Correct refusal (kb_answerable=false) | n/a | 100.0% (2/2) |
| False refusal (kb_answerable=true) | n/a | n/a |
| Numeric groundedness vs retrieved context | n/a | 100.0% (4/4) |
| Numeric groundedness vs whole KB | n/a | 100.0% (4/4) |
| Numeric fact recall vs reference | n/a | n/a |

## Replies (corrected labels)

| Metric | baseline | engine |
|---|---|---|
| Scored replies (non-mock) | 0 (excluded 60) | 7 (excluded 53) |
| Script match | n/a | 100.0% (7/7) |
| Register match (en vs romanized ne, Latin replies) | n/a | 100.0% (3/3) |
| Correct refusal (kb_answerable=false) | n/a | 100.0% (2/2) |
| False refusal (kb_answerable=true) | n/a | n/a |
| Numeric groundedness vs retrieved context | n/a | 100.0% (4/4) |
| Numeric groundedness vs whole KB | n/a | 100.0% (4/4) |
| Numeric fact recall vs reference | n/a | n/a |
