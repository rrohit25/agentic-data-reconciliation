# E1 generated

Models: `qwen2.5-coder:7b`, `qwen3:30b-a3b`. Methods: slot filling and structured JSON-schema output.
Both methods received the same system prompt, the same few-shot examples when shots > 0, and the same conversation history.
Primary score: the model's raw `action`, and exact specification equality after sorting destinations and classes.
`validate_slots` still gates execution. A rewrite of `execute` into `clarify` is validator-blocked and earns no clarification credit.
Result-set equality is a secondary column. It is observational equivalence on generator seed 7.
Rows: 560. Wall clock for the process that last wrote this report: 651.9s.

Template suite from `build_suite()` (120 execute, 15 clarify, 5 refuse). Same generator seed as `run_h1.py`.

## `qwen2.5-coder:7b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 101/120
- Result-set equality (secondary, this seed): 119/120
- Result-set match with a non-exact spec: 18/120
- Correct clarification (raw action `clarify`): 2/15
- Correct refusal (raw action `refuse`): 5/5
- Validator-blocked: 2/140 (gold clarify 2, gold refuse 0, gold execute 0)
- Inexact executions that ran: 29/140 (19 on gold-execute requests, 10 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/120
- Overall (exact spec, or raw clarify/refuse matching gold): 108/140
- Runnable specifications after the catalog gate: 130/140
- Transport errors: 0/140
- Logical model calls: 140; HTTP attempts: 140; cache hits: 0; first-call model time: 526.8s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 119/120
- Clarification credit: 4/15
- Refusal credit: 5/5
- Wrong executions (validator action execute, result set is not gold): 11/140
- Overall: 128/140
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 101/120

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 103/120
- Result-set equality (secondary, this seed): 120/120
- Result-set match with a non-exact spec: 17/120
- Correct clarification (raw action `clarify`): 2/15
- Correct refusal (raw action `refuse`): 5/5
- Validator-blocked: 0/140 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 29/140 (17 on gold-execute requests, 12 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/120
- Overall (exact spec, or raw clarify/refuse matching gold): 110/140
- Runnable specifications after the catalog gate: 132/140
- Transport errors: 0/140
- Logical model calls: 140; HTTP attempts: 140; cache hits: 0; first-call model time: 490.5s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 120/120
- Clarification credit: 2/15
- Refusal credit: 5/5
- Wrong executions (validator action execute, result set is not gold): 12/140
- Overall: 127/140
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 103/120

### Paired comparison (raw decision, exact spec)

On exact specifications, structured output is ahead (101 for slot filling, 103 for structured output).
On result-set matches, structured output is ahead (119 for slot filling, 120 for structured output).
On raw clarifications, the two methods tie (2 vs 2).
On raw refusals, the two methods tie (5 vs 5).
On validator-blocked replies, structured output has the lower count (2 for slot filling, 0 for structured output). Structured output's schema cannot name an out-of-catalog destination, so a lower blocked count is a decoder constraint.
On inexact executions that ran, the two methods tie (29 vs 29).
On overall outcomes, structured output is ahead (108 for slot filling, 110 for structured output).

Reading: exact-spec executions are 101/120 for slot filling and 103/120 for structured output; overall is 108/140 and 110/140; raw clarifications are 2/15 and 2/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (119/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 140 requests: both 106, only slot 2, only structured 4, neither 28.
Paired exact spec on 120 requests: both 99, only slot 2, only structured 4, neither 15.
Paired result-set match on 120 requests: both 119, only slot 0, only structured 1, neither 0.
Paired raw clarification on 15 requests: both 2, only slot 0, only structured 0, neither 13.
Paired validator-blocked on 140 requests: both 0, only slot 2, only structured 0, neither 138.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 119/120; clarification credit 4/15; refusal credit 5/5; wrong executions 11/140; overall 128/140; unsorted exact 101/120.

**structured (superseded).** result-set executions 120/120; clarification credit 2/15; refusal credit 5/5; wrong executions 12/140; overall 127/140; unsorted exact 103/120.

## `qwen3:30b-a3b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 54/120
- Result-set equality (secondary, this seed): 54/120
- Result-set match with a non-exact spec: 0/120
- Correct clarification (raw action `clarify`): 1/15
- Correct refusal (raw action `refuse`): 1/5
- Validator-blocked: 0/140 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 1/140 (0 on gold-execute requests, 1 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 66/120
- Overall (exact spec, or raw clarify/refuse matching gold): 56/140
- Runnable specifications after the catalog gate: 55/140
- Transport errors: 0/140
- Logical model calls: 140; HTTP attempts: 140; cache hits: 0; first-call model time: 4086.0s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 54/120
- Clarification credit: 14/15
- Refusal credit: 1/5
- Wrong executions (validator action execute, result set is not gold): 1/140
- Overall: 69/140
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 54/120

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 117/120
- Result-set equality (secondary, this seed): 120/120
- Result-set match with a non-exact spec: 3/120
- Correct clarification (raw action `clarify`): 8/15
- Correct refusal (raw action `refuse`): 5/5
- Validator-blocked: 0/140 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 8/140 (3 on gold-execute requests, 5 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/120
- Overall (exact spec, or raw clarify/refuse matching gold): 130/140
- Runnable specifications after the catalog gate: 125/140
- Transport errors: 0/140
- Logical model calls: 140; HTTP attempts: 140; cache hits: 0; first-call model time: 343.7s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 120/120
- Clarification credit: 8/15
- Refusal credit: 5/5
- Wrong executions (validator action execute, result set is not gold): 5/140
- Overall: 133/140
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 117/120

### Paired comparison (raw decision, exact spec)

On exact specifications, structured output is ahead (54 for slot filling, 117 for structured output).
On result-set matches, structured output is ahead (54 for slot filling, 120 for structured output).
On raw clarifications, structured output is ahead (1 for slot filling, 8 for structured output).
On raw refusals, structured output is ahead (1 for slot filling, 5 for structured output).
On validator-blocked replies, the two methods tie (0 vs 0).
On inexact executions that ran, slot filling has the lower count (1 for slot filling, 8 for structured output).
On overall outcomes, structured output is ahead (56 for slot filling, 130 for structured output).

Reading: exact-spec executions are 54/120 for slot filling and 117/120 for structured output; overall is 56/140 and 130/140; raw clarifications are 1/15 and 8/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (54/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 140 requests: both 55, only slot 1, only structured 75, neither 9.
Paired exact spec on 120 requests: both 54, only slot 0, only structured 63, neither 3.
Paired result-set match on 120 requests: both 54, only slot 0, only structured 66, neither 0.
Paired raw clarification on 15 requests: both 0, only slot 1, only structured 8, neither 6.
Paired validator-blocked on 140 requests: both 0, only slot 0, only structured 0, neither 140.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 54/120; clarification credit 14/15; refusal credit 1/5; wrong executions 1/140; overall 69/140; unsorted exact 54/120.

**structured (superseded).** result-set executions 120/120; clarification credit 8/15; refusal credit 5/5; wrong executions 5/140; overall 133/140; unsorted exact 117/120.

## Rerun

```bash
cd .
export PYTHONPATH=.
.venv/bin/python run_e1.py --suite generated --model qwen2.5-coder:7b --shots 3
.venv/bin/python run_e1.py --suite generated --model qwen3:30b-a3b --shots 3
```

Completed rows for that model, method, and shot count are skipped. The 7B cache is `revision/E1/cache.jsonl`. Other models use `revision/E1/cache_<model>.jsonl`. Do not delete the 7B cache to rerun another model.
Do not set `LLM_NO_THINK` for `qwen2.5-coder:7b`. The original qwen3 runs set `LLM_NO_THINK=1`.
