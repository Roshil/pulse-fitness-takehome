# Metric validation

137 items from corrected reference answers + cited docs.

## Numeric groundedness checker (deterministic)

| category | correct verdict |
|---|---|
| original | 39/40 |
| number_swap | 16/22 |
| invented_claim | 31/40 |
| branch_swap | 0/18 |
| negation_flip | 0/17 |

Original references flagged as ungrounded are false alarms; inspect them below.

- false alarm c016: [1000]

## Refusal detector

- False positives on 40 reference answers (all are real answers; 13 are negative facts): 0 []
- Detected on the engine's own refusal templates: 6/6 (a sanity check only; free-text refusals from a live model are what matters, see --judge)

## LLM judge

Not run (needs ANTHROPIC_API_KEY and --judge). Until it is, groundedness is reported only by the numeric checker, whose blind spots are quantified above.