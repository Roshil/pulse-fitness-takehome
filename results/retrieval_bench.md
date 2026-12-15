# Retrieval benchmark

Hit = at least one gold doc retrieved.

## labelled set

| system | en | ne_deva | ne_latin | mixed | ALL |
|---|---|---|---|---|---|
| baseline (keyword, k=5) | 15/15 | 6/12 | 8/10 | 1/3 | 30/40 |
| bm25 no glossary (k=4) | 15/15 | 6/12 | 7/10 | 3/3 | 31/40 |
| bm25 + glossary (k=4) | 15/15 | 12/12 | 10/10 | 3/3 | 40/40 |

## heldout set

| system | en | ne_deva | ne_latin | mixed | ALL |
|---|---|---|---|---|---|
| baseline (keyword, k=5) | 11/15 | 8/15 | 11/12 | 3/3 | 33/45 |
| bm25 no glossary (k=4) | 11/15 | 8/15 | 11/12 | 3/3 | 33/45 |
| bm25 + glossary (k=4) | 13/15 | 14/15 | 12/12 | 3/3 | 42/45 |
| ↳ misses | Who owns the company and when did you start?; Can my 12 year old come to the gym with me?; सदस्यता रोक्न मिल्छ? म विदेश जाँदैछु। | | | | |

## Spelling perturbation (romanized + mixed queries, 5 variants each, seed 7)

| family | baseline | bm25 + glossary |
|---|---|---|
| original | 23/28 (82%) | 28/28 (100%) |
| in-rule | 82/140 (59%) | 140/140 (100%) |
| out-rule: x/6/ena | 115/140 (82%) | 140/140 (100%) |
| out-rule: dropped vowels | 85/140 (61%) | 111/140 (79%) |

Example variants: *original*: `membership kati parcha monthly?`; *in-rule*: `membersheep kaati parchha monthly?`; *out-rule: x/6/ena*: `membership kati parxa monthly?`; *out-rule: dropped vowels*: `mmbrshp kati prcha mnthly?`
