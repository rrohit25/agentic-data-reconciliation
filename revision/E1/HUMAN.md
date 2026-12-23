# E1 human

Models: `qwen2.5-coder:7b`, `qwen3:30b-a3b`. Methods: slot filling and structured JSON-schema output.
Both methods received the same system prompt, the same few-shot examples when shots > 0, and the same conversation history.
Primary score: the model's raw `action`, and exact specification equality after sorting destinations and classes.
`validate_slots` still gates execution. A rewrite of `execute` into `clarify` is validator-blocked and earns no clarification credit.
Result-set equality is a secondary column. It is observational equivalence on generator seed 7.
Rows: 480. Wall clock for the process that last wrote this report: 1813.5s.

All 60 author-written questions. Single turn each. The file `nl/human_suite.jsonl` was not modified.

## `qwen2.5-coder:7b` shots=0

Example count per request: 0. Zero-shot: the system prompt is `SLOT_PROMPT` alone.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 11/26
- Result-set equality (secondary, this seed): 16/26
- Result-set match with a non-exact spec: 5/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 2/5
- Validator-blocked: 5/60 (gold clarify 4, gold refuse 1, gold execute 0)
- Inexact executions that ran: 42/60 (15 on gold-execute requests, 27 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/26
- Overall (exact spec, or raw clarify/refuse matching gold): 13/60
- Runnable specifications after the catalog gate: 53/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 0; first-call model time: 199.9s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 16/26
- Clarification credit: 4/29
- Refusal credit: 2/5
- Wrong executions (validator action execute, result set is not gold): 37/60
- Overall: 22/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 9/26

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 11/26
- Result-set equality (secondary, this seed): 16/26
- Result-set match with a non-exact spec: 5/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 2/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 47/60 (15 on gold-execute requests, 32 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/26
- Overall (exact spec, or raw clarify/refuse matching gold): 13/60
- Runnable specifications after the catalog gate: 58/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 0; first-call model time: 206.5s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 16/26
- Clarification credit: 0/29
- Refusal credit: 2/5
- Wrong executions (validator action execute, result set is not gold): 42/60
- Overall: 18/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 9/26

### Paired comparison (raw decision, exact spec)

On exact specifications, the two methods tie (11 vs 11).
On result-set matches, the two methods tie (16 vs 16).
On raw clarifications, the two methods tie (0 vs 0).
On raw refusals, the two methods tie (2 vs 2).
On validator-blocked replies, structured output has the lower count (5 for slot filling, 0 for structured output). Structured output's schema cannot name an out-of-catalog destination, so a lower blocked count is a decoder constraint.
On inexact executions that ran, slot filling has the lower count (42 for slot filling, 47 for structured output).
On overall outcomes, the two methods tie (13 vs 13).

Reading: exact-spec executions are 11/26 for slot filling and 11/26 for structured output; overall is 13/60 and 13/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (16/26 and 16/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 60 requests: both 12, only slot 1, only structured 1, neither 46.
Paired exact spec on 26 requests: both 10, only slot 1, only structured 1, neither 14.
Paired result-set match on 26 requests: both 15, only slot 1, only structured 1, neither 9.
Paired raw clarification on 29 requests: both 0, only slot 0, only structured 0, neither 29.
Paired validator-blocked on 60 requests: both 0, only slot 5, only structured 0, neither 55.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 16/26; clarification credit 4/29; refusal credit 2/5; wrong executions 37/60; overall 22/60; unsorted exact 9/26.

**structured (superseded).** result-set executions 16/26; clarification credit 0/29; refusal credit 2/5; wrong executions 42/60; overall 18/60; unsorted exact 9/26.

## `qwen2.5-coder:7b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 16/26
- Result-set equality (secondary, this seed): 18/26
- Result-set match with a non-exact spec: 2/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 2/5
- Validator-blocked: 8/60 (gold clarify 6, gold refuse 2, gold execute 0)
- Inexact executions that ran: 34/60 (10 on gold-execute requests, 24 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/26
- Overall (exact spec, or raw clarify/refuse matching gold): 18/60
- Runnable specifications after the catalog gate: 50/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 9; first-call model time: 205.4s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 18/26
- Clarification credit: 6/29
- Refusal credit: 2/5
- Wrong executions (validator action execute, result set is not gold): 32/60
- Overall: 26/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 12/26

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 16/26
- Result-set equality (secondary, this seed): 18/26
- Result-set match with a non-exact spec: 2/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 2/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 42/60 (10 on gold-execute requests, 32 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/26
- Overall (exact spec, or raw clarify/refuse matching gold): 18/60
- Runnable specifications after the catalog gate: 58/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 9; first-call model time: 199.4s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 18/26
- Clarification credit: 0/29
- Refusal credit: 2/5
- Wrong executions (validator action execute, result set is not gold): 40/60
- Overall: 20/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 12/26

### Paired comparison (raw decision, exact spec)

On exact specifications, the two methods tie (16 vs 16).
On result-set matches, the two methods tie (18 vs 18).
On raw clarifications, the two methods tie (0 vs 0).
On raw refusals, the two methods tie (2 vs 2).
On validator-blocked replies, structured output has the lower count (8 for slot filling, 0 for structured output). Structured output's schema cannot name an out-of-catalog destination, so a lower blocked count is a decoder constraint.
On inexact executions that ran, slot filling has the lower count (34 for slot filling, 42 for structured output).
On overall outcomes, the two methods tie (18 vs 18).

Reading: exact-spec executions are 16/26 for slot filling and 16/26 for structured output; overall is 18/60 and 18/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (18/26 and 18/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 60 requests: both 18, only slot 0, only structured 0, neither 42.
Paired exact spec on 26 requests: both 16, only slot 0, only structured 0, neither 10.
Paired result-set match on 26 requests: both 18, only slot 0, only structured 0, neither 8.
Paired raw clarification on 29 requests: both 0, only slot 0, only structured 0, neither 29.
Paired validator-blocked on 60 requests: both 0, only slot 8, only structured 0, neither 52.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 18/26; clarification credit 6/29; refusal credit 2/5; wrong executions 32/60; overall 26/60; unsorted exact 12/26.

**structured (superseded).** result-set executions 18/26; clarification credit 0/29; refusal credit 2/5; wrong executions 40/60; overall 20/60; unsorted exact 12/26.

## `qwen3:30b-a3b` shots=0

Example count per request: 0. Zero-shot: the system prompt is `SLOT_PROMPT` alone.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 4/26
- Result-set equality (secondary, this seed): 4/26
- Result-set match with a non-exact spec: 0/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 0/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 4/60 (1 on gold-execute requests, 3 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 21/26
- Overall (exact spec, or raw clarify/refuse matching gold): 4/60
- Runnable specifications after the catalog gate: 8/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 0; first-call model time: 1669.7s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 4/26
- Clarification credit: 26/29
- Refusal credit: 0/5
- Wrong executions (validator action execute, result set is not gold): 4/60
- Overall: 30/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 3/26

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 17/26
- Result-set equality (secondary, this seed): 19/26
- Result-set match with a non-exact spec: 2/26
- Correct clarification (raw action `clarify`): 13/29
- Correct refusal (raw action `refuse`): 2/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 25/60 (9 on gold-execute requests, 16 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/26
- Overall (exact spec, or raw clarify/refuse matching gold): 32/60
- Runnable specifications after the catalog gate: 42/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 0; first-call model time: 138.5s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 19/26
- Clarification credit: 13/29
- Refusal credit: 2/5
- Wrong executions (validator action execute, result set is not gold): 23/60
- Overall: 34/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 12/26

### Paired comparison (raw decision, exact spec)

On exact specifications, structured output is ahead (4 for slot filling, 17 for structured output).
On result-set matches, structured output is ahead (4 for slot filling, 19 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 13 for structured output).
On raw refusals, structured output is ahead (0 for slot filling, 2 for structured output).
On validator-blocked replies, the two methods tie (0 vs 0).
On inexact executions that ran, slot filling has the lower count (4 for slot filling, 25 for structured output).
On overall outcomes, structured output is ahead (4 for slot filling, 32 for structured output).

Reading: exact-spec executions are 4/26 for slot filling and 17/26 for structured output; overall is 4/60 and 32/60; raw clarifications are 0/29 and 13/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (4/26 and 19/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 60 requests: both 3, only slot 1, only structured 29, neither 27.
Paired exact spec on 26 requests: both 3, only slot 1, only structured 14, neither 8.
Paired result-set match on 26 requests: both 3, only slot 1, only structured 16, neither 6.
Paired raw clarification on 29 requests: both 0, only slot 0, only structured 13, neither 16.
Paired validator-blocked on 60 requests: both 0, only slot 0, only structured 0, neither 60.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 4/26; clarification credit 26/29; refusal credit 0/5; wrong executions 4/60; overall 30/60; unsorted exact 3/26.

**structured (superseded).** result-set executions 19/26; clarification credit 13/29; refusal credit 2/5; wrong executions 23/60; overall 34/60; unsorted exact 12/26.

## `qwen3:30b-a3b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 10/26
- Result-set equality (secondary, this seed): 10/26
- Result-set match with a non-exact spec: 0/26
- Correct clarification (raw action `clarify`): 0/29
- Correct refusal (raw action `refuse`): 0/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 5/60 (1 on gold-execute requests, 4 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 15/26
- Overall (exact spec, or raw clarify/refuse matching gold): 10/60
- Runnable specifications after the catalog gate: 15/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 9; first-call model time: 1633.2s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 10/26
- Clarification credit: 25/29
- Refusal credit: 0/5
- Wrong executions (validator action execute, result set is not gold): 5/60
- Overall: 35/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 7/26

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 16/26
- Result-set equality (secondary, this seed): 17/26
- Result-set match with a non-exact spec: 1/26
- Correct clarification (raw action `clarify`): 17/29
- Correct refusal (raw action `refuse`): 3/5
- Validator-blocked: 0/60 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 20/60 (8 on gold-execute requests, 12 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 2/26
- Overall (exact spec, or raw clarify/refuse matching gold): 36/60
- Runnable specifications after the catalog gate: 36/60
- Transport errors: 0/60
- Logical model calls: 60; HTTP attempts: 60; cache hits: 9; first-call model time: 155.8s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 17/26
- Clarification credit: 17/29
- Refusal credit: 3/5
- Wrong executions (validator action execute, result set is not gold): 19/60
- Overall: 37/60
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 12/26

### Paired comparison (raw decision, exact spec)

On exact specifications, structured output is ahead (10 for slot filling, 16 for structured output).
On result-set matches, structured output is ahead (10 for slot filling, 17 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 17 for structured output).
On raw refusals, structured output is ahead (0 for slot filling, 3 for structured output).
On validator-blocked replies, the two methods tie (0 vs 0).
On inexact executions that ran, slot filling has the lower count (5 for slot filling, 20 for structured output).
On overall outcomes, structured output is ahead (10 for slot filling, 36 for structured output).

Reading: exact-spec executions are 10/26 for slot filling and 16/26 for structured output; overall is 10/60 and 36/60; raw clarifications are 0/29 and 17/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (10/26 and 17/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

Paired overall correct on 60 requests: both 7, only slot 3, only structured 29, neither 21.
Paired exact spec on 26 requests: both 7, only slot 3, only structured 9, neither 7.
Paired result-set match on 26 requests: both 7, only slot 3, only structured 10, neither 6.
Paired raw clarification on 29 requests: both 0, only slot 0, only structured 17, neither 12.
Paired validator-blocked on 60 requests: both 0, only slot 0, only structured 0, neither 60.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 10/26; clarification credit 25/29; refusal credit 0/5; wrong executions 5/60; overall 35/60; unsorted exact 7/26.

**structured (superseded).** result-set executions 17/26; clarification credit 17/29; refusal credit 3/5; wrong executions 19/60; overall 37/60; unsorted exact 12/26.

## Rerun

```bash
cd .
export PYTHONPATH=.
.venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 0
.venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 3
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 0
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 3
```

Completed rows for that model, method, and shot count are skipped. The 7B cache is `revision/E1/cache.jsonl`. Other models use `revision/E1/cache_<model>.jsonl`. Do not delete the 7B cache to rerun another model.
Do not set `LLM_NO_THINK` for `qwen2.5-coder:7b`. The original qwen3 runs set `LLM_NO_THINK=1`.
