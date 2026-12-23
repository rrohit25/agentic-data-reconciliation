# E1 results

Primary score is the model's raw action and exact specification equality (destinations and classes sorted, numbers coerced).
An `execute` that `validate_slots` rewrites to `clarify` is validator-blocked. It is not a correct clarification.
Result-set equality is secondary. It is whether this seed's `(destination, txn_id)` set matches, including specs that are off by one cent or that name extra classes on an empty window.
Last report wall clock: 652.0s. The 7B completions stay in `revision/E1/cache.jsonl`. Each other model uses its own `revision/E1/cache_<model>.jsonl`.

## Raw clarification by model

With 0 examples, raw clarification stays at 0/29 for slot filling and rises from 0/29 to 13/29 for structured output, from `qwen2.5-coder:7b` to `qwen3:30b-a3b`. With 3 examples, raw clarification stays at 0/29 for slot filling and rises from 0/29 to 17/29 for structured output, from `qwen2.5-coder:7b` to `qwen3:30b-a3b`.

| suite | model | shots | method | raw clarification | exact spec | overall |
|---|---|---:|---|---:|---:|---:|
| pilot | `qwen2.5-coder:7b` | 3 | slot | 0/3 | 6/6 | 7/10 |
| pilot | `qwen2.5-coder:7b` | 3 | structured | 0/3 | 6/6 | 7/10 |
| pilot | `qwen3:30b-a3b` | 3 | slot | 0/3 | 4/6 | 4/10 |
| pilot | `qwen3:30b-a3b` | 3 | structured | 1/3 | 5/6 | 7/10 |
| human | `qwen2.5-coder:7b` | 0 | slot | 0/29 | 11/26 | 13/60 |
| human | `qwen2.5-coder:7b` | 0 | structured | 0/29 | 11/26 | 13/60 |
| human | `qwen2.5-coder:7b` | 3 | slot | 0/29 | 16/26 | 18/60 |
| human | `qwen2.5-coder:7b` | 3 | structured | 0/29 | 16/26 | 18/60 |
| human | `qwen3:30b-a3b` | 0 | slot | 0/29 | 4/26 | 4/60 |
| human | `qwen3:30b-a3b` | 0 | structured | 13/29 | 17/26 | 32/60 |
| human | `qwen3:30b-a3b` | 3 | slot | 0/29 | 10/26 | 10/60 |
| human | `qwen3:30b-a3b` | 3 | structured | 17/29 | 16/26 | 36/60 |
| generated | `qwen2.5-coder:7b` | 3 | slot | 2/15 | 101/120 | 108/140 |
| generated | `qwen2.5-coder:7b` | 3 | structured | 2/15 | 103/120 | 110/140 |
| generated | `qwen3:30b-a3b` | 3 | slot | 1/15 | 54/120 | 56/140 |
| generated | `qwen3:30b-a3b` | 3 | structured | 8/15 | 117/120 | 130/140 |

## Interpretation

`qwen2.5-coder:7b`, pilot, 3 examples: exact-spec execution ties at 6/6; overall ties at 7/10; raw clarifications are 0/3 and 0/3. `pilot_fu` uses the frozen gold spec for h01 as its history, so an exact score on that turn is not evidence of follow-up skill. `qwen3:30b-a3b`, pilot, 3 examples: exact-spec execution is 4/6 for slot filling and 5/6 for structured output; overall is 4/10 for slot filling and 7/10 for structured output; raw clarifications are 0/3 and 1/3. `pilot_fu` uses the frozen gold spec for h01 as its history, so an exact score on that turn is not evidence of follow-up skill. `qwen2.5-coder:7b`, human, 0 examples: exact-spec execution ties at 11/26; overall ties at 13/60; raw clarifications are 0/29 and 0/29. `qwen2.5-coder:7b`, human, 3 examples: exact-spec execution ties at 16/26; overall ties at 18/60; raw clarifications are 0/29 and 0/29. `qwen3:30b-a3b`, human, 0 examples: exact-spec execution is 4/26 for slot filling and 17/26 for structured output; overall is 4/60 for slot filling and 32/60 for structured output; raw clarifications are 0/29 and 13/29. `qwen3:30b-a3b`, human, 3 examples: exact-spec execution is 10/26 for slot filling and 16/26 for structured output; overall is 10/60 for slot filling and 36/60 for structured output; raw clarifications are 0/29 and 17/29. `qwen2.5-coder:7b`, generated, 3 examples: exact-spec execution is 101/120 for slot filling and 103/120 for structured output; overall is 108/140 for slot filling and 110/140 for structured output; raw clarifications are 2/15 and 2/15. `qwen3:30b-a3b`, generated, 3 examples: exact-spec execution is 54/120 for slot filling and 117/120 for structured output; overall is 56/140 for slot filling and 130/140 for structured output; raw clarifications are 1/15 and 8/15. With 0 examples, raw clarification stays at 0/29 for slot filling and rises from 0/29 to 13/29 for structured output, from `qwen2.5-coder:7b` to `qwen3:30b-a3b`. With 3 examples, raw clarification stays at 0/29 for slot filling and rises from 0/29 to 17/29 for structured output, from `qwen2.5-coder:7b` to `qwen3:30b-a3b`. The 0/29 slot-filling rate for `qwen3:30b-a3b` is unparseable prose hitting the token cap, not a parsed decision to clarify or to execute. Counts and the command list are in `revision/E1/LARGER_MODEL.md`. For `qwen2.5-coder:7b` with three examples, normalized exact match adds h06, h19, h34, and h40 relative to the superseded unsorted exact match (16/26 against 12/26). Result-set equality stays a secondary column. Where it exceeds exact-spec match, the extra agreements are wrong cent thresholds or wrong class lists that happen to return this seed's ids. A structured-output validator-blocked count of zero means the schema cannot emit an out-of-catalog destination. It is not, by itself, evidence that the model chose to clarify. The superseded appendix is the previous 7B publication: a validator rewrite of execute into clarify received clarification credit, and a matching result set received execution credit.

pilot, `qwen2.5-coder:7b`, shots=3: Reading: exact-spec executions are 6/6 for slot filling and 6/6 for structured output; overall is 7/10 and 7/10; raw clarifications are 0/3 and 0/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (6/6 and 6/6).

pilot, `qwen3:30b-a3b`, shots=3: Reading: exact-spec executions are 4/6 for slot filling and 5/6 for structured output; overall is 4/10 and 7/10; raw clarifications are 0/3 and 1/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (4/6 and 5/6).

human, `qwen2.5-coder:7b`, shots=0: Reading: exact-spec executions are 11/26 for slot filling and 11/26 for structured output; overall is 13/60 and 13/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (16/26 and 16/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

human, `qwen2.5-coder:7b`, shots=3: Reading: exact-spec executions are 16/26 for slot filling and 16/26 for structured output; overall is 18/60 and 18/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (18/26 and 18/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

human, `qwen3:30b-a3b`, shots=0: Reading: exact-spec executions are 4/26 for slot filling and 17/26 for structured output; overall is 4/60 and 32/60; raw clarifications are 0/29 and 13/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (4/26 and 19/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

human, `qwen3:30b-a3b`, shots=3: Reading: exact-spec executions are 10/26 for slot filling and 16/26 for structured output; overall is 10/60 and 36/60; raw clarifications are 0/29 and 17/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (10/26 and 17/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

generated, `qwen2.5-coder:7b`, shots=3: Reading: exact-spec executions are 101/120 for slot filling and 103/120 for structured output; overall is 108/140 and 110/140; raw clarifications are 2/15 and 2/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (119/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

generated, `qwen3:30b-a3b`, shots=3: Reading: exact-spec executions are 54/120 for slot filling and 117/120 for structured output; overall is 56/140 and 130/140; raw clarifications are 1/15 and 8/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (54/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

## pilot

File: `revision/E1/pilot.jsonl` (40 rows). Detail: `revision/E1/PILOT.md`.

### `qwen2.5-coder:7b`, shots=3

**slot, raw decision.** exact spec 6/6; result-set match 6/6; non-exact set matches 0/6; raw clarification 0/3; raw refusal 1/1; validator-blocked 0/10; inexact runs 3/10; overall 7/10.

**structured, raw decision.** exact spec 6/6; result-set match 6/6; non-exact set matches 0/6; raw clarification 0/3; raw refusal 1/1; validator-blocked 0/10; inexact runs 3/10; overall 7/10.

On exact specifications, the two methods tie (6 vs 6).
On raw clarifications, the two methods tie (0 vs 0).
On overall outcomes, the two methods tie (7 vs 7).

Reading: exact-spec executions are 6/6 for slot filling and 6/6 for structured output; overall is 7/10 and 7/10; raw clarifications are 0/3 and 0/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (6/6 and 6/6).

### `qwen3:30b-a3b`, shots=3

**slot, raw decision.** exact spec 4/6; result-set match 4/6; non-exact set matches 0/6; raw clarification 0/3; raw refusal 0/1; validator-blocked 0/10; inexact runs 0/10; overall 4/10.

**structured, raw decision.** exact spec 5/6; result-set match 5/6; non-exact set matches 0/6; raw clarification 1/3; raw refusal 1/1; validator-blocked 0/10; inexact runs 2/10; overall 7/10.

On exact specifications, structured output is ahead (4 for slot filling, 5 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 1 for structured output).
On overall outcomes, structured output is ahead (4 for slot filling, 7 for structured output).

Reading: exact-spec executions are 4/6 for slot filling and 5/6 for structured output; overall is 4/10 and 7/10; raw clarifications are 0/3 and 1/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (4/6 and 5/6).

## human

File: `revision/E1/human.jsonl` (480 rows). Detail: `revision/E1/HUMAN.md`.

### `qwen2.5-coder:7b`, shots=0

**slot, raw decision.** exact spec 11/26; result-set match 16/26; non-exact set matches 5/26; raw clarification 0/29; raw refusal 2/5; validator-blocked 5/60; inexact runs 42/60; overall 13/60.

**structured, raw decision.** exact spec 11/26; result-set match 16/26; non-exact set matches 5/26; raw clarification 0/29; raw refusal 2/5; validator-blocked 0/60; inexact runs 47/60; overall 13/60.

On exact specifications, the two methods tie (11 vs 11).
On raw clarifications, the two methods tie (0 vs 0).
On overall outcomes, the two methods tie (13 vs 13).

Reading: exact-spec executions are 11/26 for slot filling and 11/26 for structured output; overall is 13/60 and 13/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (16/26 and 16/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

### `qwen2.5-coder:7b`, shots=3

**slot, raw decision.** exact spec 16/26; result-set match 18/26; non-exact set matches 2/26; raw clarification 0/29; raw refusal 2/5; validator-blocked 8/60; inexact runs 34/60; overall 18/60.

**structured, raw decision.** exact spec 16/26; result-set match 18/26; non-exact set matches 2/26; raw clarification 0/29; raw refusal 2/5; validator-blocked 0/60; inexact runs 42/60; overall 18/60.

On exact specifications, the two methods tie (16 vs 16).
On raw clarifications, the two methods tie (0 vs 0).
On overall outcomes, the two methods tie (18 vs 18).

Reading: exact-spec executions are 16/26 for slot filling and 16/26 for structured output; overall is 18/60 and 18/60; raw clarifications are 0/29 and 0/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (18/26 and 18/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

### `qwen3:30b-a3b`, shots=0

**slot, raw decision.** exact spec 4/26; result-set match 4/26; non-exact set matches 0/26; raw clarification 0/29; raw refusal 0/5; validator-blocked 0/60; inexact runs 4/60; overall 4/60.

**structured, raw decision.** exact spec 17/26; result-set match 19/26; non-exact set matches 2/26; raw clarification 13/29; raw refusal 2/5; validator-blocked 0/60; inexact runs 25/60; overall 32/60.

On exact specifications, structured output is ahead (4 for slot filling, 17 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 13 for structured output).
On overall outcomes, structured output is ahead (4 for slot filling, 32 for structured output).

Reading: exact-spec executions are 4/26 for slot filling and 17/26 for structured output; overall is 4/60 and 32/60; raw clarifications are 0/29 and 13/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (4/26 and 19/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

### `qwen3:30b-a3b`, shots=3

**slot, raw decision.** exact spec 10/26; result-set match 10/26; non-exact set matches 0/26; raw clarification 0/29; raw refusal 0/5; validator-blocked 0/60; inexact runs 5/60; overall 10/60.

**structured, raw decision.** exact spec 16/26; result-set match 17/26; non-exact set matches 1/26; raw clarification 17/29; raw refusal 3/5; validator-blocked 0/60; inexact runs 20/60; overall 36/60.

On exact specifications, structured output is ahead (10 for slot filling, 16 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 17 for structured output).
On overall outcomes, structured output is ahead (10 for slot filling, 36 for structured output).

Reading: exact-spec executions are 10/26 for slot filling and 16/26 for structured output; overall is 10/60 and 36/60; raw clarifications are 0/29 and 17/29. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (10/26 and 17/26) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

## generated

File: `revision/E1/template.jsonl` (560 rows). Detail: `revision/E1/TEMPLATE.md`.

### `qwen2.5-coder:7b`, shots=3

**slot, raw decision.** exact spec 101/120; result-set match 119/120; non-exact set matches 18/120; raw clarification 2/15; raw refusal 5/5; validator-blocked 2/140; inexact runs 29/140; overall 108/140.

**structured, raw decision.** exact spec 103/120; result-set match 120/120; non-exact set matches 17/120; raw clarification 2/15; raw refusal 5/5; validator-blocked 0/140; inexact runs 29/140; overall 110/140.

On exact specifications, structured output is ahead (101 for slot filling, 103 for structured output).
On raw clarifications, the two methods tie (2 vs 2).
On overall outcomes, structured output is ahead (108 for slot filling, 110 for structured output).

Reading: exact-spec executions are 101/120 for slot filling and 103/120 for structured output; overall is 108/140 and 110/140; raw clarifications are 2/15 and 2/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (119/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

### `qwen3:30b-a3b`, shots=3

**slot, raw decision.** exact spec 54/120; result-set match 54/120; non-exact set matches 0/120; raw clarification 1/15; raw refusal 1/5; validator-blocked 0/140; inexact runs 1/140; overall 56/140.

**structured, raw decision.** exact spec 117/120; result-set match 120/120; non-exact set matches 3/120; raw clarification 8/15; raw refusal 5/5; validator-blocked 0/140; inexact runs 8/140; overall 130/140.

On exact specifications, structured output is ahead (54 for slot filling, 117 for structured output).
On raw clarifications, structured output is ahead (1 for slot filling, 8 for structured output).
On overall outcomes, structured output is ahead (56 for slot filling, 130 for structured output).

Reading: exact-spec executions are 54/120 for slot filling and 117/120 for structured output; overall is 56/140 and 130/140; raw clarifications are 1/15 and 8/15. Structured output has no clarification advantage on these rows. Result-set equality is above exact-spec match (54/120 and 120/120) because a wrong cent threshold or a wrong class list can still return this seed's gold ids.

## Superseded appendix

The table below is the scorer that `revision/E1/RESULTS.md` published before this fix, recomputed from the stored replies. Correct execution meant the result set matched on seed 7. Correct clarification meant the validator's action, so a raw `execute` with an out-of-catalog destination received clarification credit. Unsorted exact match failed when the gold destination list was not in sorted order (human h06) even though the set of destinations was right.

| suite | model | shots | method | result-set executions | clarification credit | refusal credit | wrong executions | overall | unsorted exact |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| pilot | `qwen2.5-coder:7b` | 3 | slot | 6/6 | 0/3 | 1/1 | 3/10 | 7/10 | 5/6 |
| pilot | `qwen2.5-coder:7b` | 3 | structured | 6/6 | 0/3 | 1/1 | 3/10 | 7/10 | 5/6 |
| pilot | `qwen3:30b-a3b` | 3 | slot | 4/6 | 3/3 | 0/1 | 0/10 | 7/10 | 3/6 |
| pilot | `qwen3:30b-a3b` | 3 | structured | 5/6 | 1/3 | 1/1 | 2/10 | 7/10 | 5/6 |
| human | `qwen2.5-coder:7b` | 0 | slot | 16/26 | 4/29 | 2/5 | 37/60 | 22/60 | 9/26 |
| human | `qwen2.5-coder:7b` | 0 | structured | 16/26 | 0/29 | 2/5 | 42/60 | 18/60 | 9/26 |
| human | `qwen2.5-coder:7b` | 3 | slot | 18/26 | 6/29 | 2/5 | 32/60 | 26/60 | 12/26 |
| human | `qwen2.5-coder:7b` | 3 | structured | 18/26 | 0/29 | 2/5 | 40/60 | 20/60 | 12/26 |
| human | `qwen3:30b-a3b` | 0 | slot | 4/26 | 26/29 | 0/5 | 4/60 | 30/60 | 3/26 |
| human | `qwen3:30b-a3b` | 0 | structured | 19/26 | 13/29 | 2/5 | 23/60 | 34/60 | 12/26 |
| human | `qwen3:30b-a3b` | 3 | slot | 10/26 | 25/29 | 0/5 | 5/60 | 35/60 | 7/26 |
| human | `qwen3:30b-a3b` | 3 | structured | 17/26 | 17/29 | 3/5 | 19/60 | 37/60 | 12/26 |
| generated | `qwen2.5-coder:7b` | 3 | slot | 119/120 | 4/15 | 5/5 | 11/140 | 128/140 | 101/120 |
| generated | `qwen2.5-coder:7b` | 3 | structured | 120/120 | 2/15 | 5/5 | 12/140 | 127/140 | 103/120 |
| generated | `qwen3:30b-a3b` | 3 | slot | 54/120 | 14/15 | 1/5 | 1/140 | 69/140 | 54/120 |
| generated | `qwen3:30b-a3b` | 3 | structured | 120/120 | 8/15 | 5/5 | 5/140 | 133/140 | 117/120 |

## Rerun

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
export PYTHONPATH=.
.venv/bin/python run_e1.py --rescore
.venv/bin/python run_e1.py --freeze
.venv/bin/python run_e1.py --selfcheck
.venv/bin/python run_e1.py --suite pilot --model qwen2.5-coder:7b --shots 3
.venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 0
.venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 3
.venv/bin/python run_e1.py --suite generated --model qwen2.5-coder:7b --shots 3
```
