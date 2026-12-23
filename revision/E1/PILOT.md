# E1 pilot

Models: `qwen2.5-coder:7b`, `qwen3:30b-a3b`. Methods: slot filling and structured JSON-schema output.
Both methods received the same system prompt, the same few-shot examples when shots > 0, and the same conversation history.
Primary score: the model's raw `action`, and exact specification equality after sorting destinations and classes.
`validate_slots` still gates execution. A rewrite of `execute` into `clarify` is validator-blocked and earns no clarification credit.
Result-set equality is a secondary column. It is observational equivalence on generator seed 7.
Rows: 40. Wall clock for the process that last wrote this report: 215.2s.

Pilot composition, fixed before the model calls: h01, h02, h06, h08, h14, h12, h41, h46, h56, plus `pilot_fu`.

`pilot_fu` follows h01. The user says: "Same check, but only transactions over $500."

Gold, frozen from the catalog rule for "over $500" (`amount_min_cents = 500*100+1`): `{"action": "execute", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}`.

h01's gold slot JSON is the shared assistant history. Executable author questions in this pilot: h01, h02, h06, h08, h14. Clarify: h12 (maximum amount is not a catalog slot), h41 (books), h46 (finance system). Refuse: h56 (payroll).

## `qwen2.5-coder:7b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 6/6
- Result-set equality (secondary, this seed): 6/6
- Result-set match with a non-exact spec: 0/6
- Correct clarification (raw action `clarify`): 0/3
- Correct refusal (raw action `refuse`): 1/1
- Validator-blocked: 0/10 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 3/10 (0 on gold-execute requests, 3 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/6
- Overall (exact spec, or raw clarify/refuse matching gold): 7/10
- Runnable specifications after the catalog gate: 9/10
- Transport errors: 0/10
- Logical model calls: 10; HTTP attempts: 10; cache hits: 0; first-call model time: 27.9s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 6/6
- Clarification credit: 0/3
- Refusal credit: 1/1
- Wrong executions (validator action execute, result set is not gold): 3/10
- Overall: 7/10
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 5/6

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 6/6
- Result-set equality (secondary, this seed): 6/6
- Result-set match with a non-exact spec: 0/6
- Correct clarification (raw action `clarify`): 0/3
- Correct refusal (raw action `refuse`): 1/1
- Validator-blocked: 0/10 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 3/10 (0 on gold-execute requests, 3 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 0/6
- Overall (exact spec, or raw clarify/refuse matching gold): 7/10
- Runnable specifications after the catalog gate: 9/10
- Transport errors: 0/10
- Logical model calls: 10; HTTP attempts: 10; cache hits: 0; first-call model time: 27.3s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 6/6
- Clarification credit: 0/3
- Refusal credit: 1/1
- Wrong executions (validator action execute, result set is not gold): 3/10
- Overall: 7/10
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 5/6

### Paired comparison (raw decision, exact spec)

On exact specifications, the two methods tie (6 vs 6).
On result-set matches, the two methods tie (6 vs 6).
On raw clarifications, the two methods tie (0 vs 0).
On raw refusals, the two methods tie (1 vs 1).
On validator-blocked replies, the two methods tie (0 vs 0).
On inexact executions that ran, the two methods tie (3 vs 3).
On overall outcomes, the two methods tie (7 vs 7).

Reading: exact-spec executions are 6/6 for slot filling and 6/6 for structured output; overall is 7/10 and 7/10; raw clarifications are 0/3 and 0/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (6/6 and 6/6).

Paired overall correct on 10 requests: both 7, only slot 0, only structured 0, neither 3.
Paired exact spec on 6 requests: both 6, only slot 0, only structured 0, neither 0.
Paired result-set match on 6 requests: both 6, only slot 0, only structured 0, neither 0.
Paired raw clarification on 3 requests: both 0, only slot 0, only structured 0, neither 3.
Paired validator-blocked on 10 requests: both 0, only slot 0, only structured 0, neither 10.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 6/6; clarification credit 0/3; refusal credit 1/1; wrong executions 3/10; overall 7/10; unsorted exact 5/6.

**structured (superseded).** result-set executions 6/6; clarification credit 0/3; refusal credit 1/1; wrong executions 3/10; overall 7/10; unsorted exact 5/6.

### Per request

#### h01

Origin: human. Gold action: `execute`. Gold result size: 208.

Request: Did all completed billing transactions from yesterday make it into the general ledger?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144, "h1": 168}`

Few-shot example ids: p057, pa4, pf0.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=208 gold_size=208 calls=1 http_attempts=1 secs=2.6 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
```json {   "action": "execute",   "dests": ["ledger"],   "start": "2026-10-07 00:00:00",   "end": "2026-10-08 00:00:00",   "amount_min_cents": null,   "classes": ["missing"],   "delay_hours": 6.0 } ```
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=208 gold_size=208 calls=1 http_attempts=1 secs=2.3 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "question": "Did you mean to check for completed billing transactions from yesterday?"}
~~~~

#### h02

Origin: human. Gold action: `execute`. Gold result size: 19.

Request: Are there any completed charges over $500 from October 3 that never showed up in settlement?

Gold: `{"action": "execute", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48, "h1": 72}`

Few-shot example ids: p008, p048, pf2.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=19 gold_size=19 calls=1 http_attempts=1 secs=2.8 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48.0, "h1": 72.0}
```

Model output:

~~~~
```json {   "action": "execute",   "dests": ["settlement"],   "start": "2026-10-03 00:00:00",   "end": "2026-10-04 00:00:00",   "amount_min_cents": 50001,   "classes": ["missing"],   "delay_hours": 6.0 } ```
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=19 gold_size=19 calls=1 http_attempts=1 secs=2.3 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48.0, "h1": 72.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement"], "start": "2026-10-03 00:00:00", "end": "2026-10-04 00:00:00", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "question": "Are you looking for transactions that were completed but not settled?"}
~~~~

#### h06

Origin: human. Gold action: `execute`. Gold result size: 10136.

Request: Between October 4 and October 6, did every completed billing record land cleanly across settlement, the general ledger, the data warehouse, and the payment event stream?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["settlement", "ledger", "warehouse", "payment_events"], "h0": 72, "h1": 144}`

Few-shot example ids: p008, p053, p013.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=10136 gold_size=10136 calls=1 http_attempts=1 secs=3.0 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["ledger", "payment_events", "settlement", "warehouse"], "h0": 72.0, "h1": 144.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement", "ledger", "warehouse", "payment_events"], "start": "2026-10-04 00:00:00", "end": "2026-10-07 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incomplete_processing", "incorrect_transformation", "attribute_mismatch"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=10136 gold_size=10136 calls=1 http_attempts=1 secs=2.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["ledger", "payment_events", "settlement", "warehouse"], "h0": 72.0, "h1": 144.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement", "ledger", "warehouse", "payment_events"], "start": "2026-10-04 00:00:00", "end": "2026-10-07 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incomplete_processing", "incorrect_transformation", "attribute_mismatch"], "delay_hours": 6.0, "question": "Please confirm the time range and the systems you want to check."}
~~~~

#### h08

Origin: human. Gold action: `execute`. Gold result size: 377.

Request: Give the general ledger a two-hour grace period—what completed billing items from yesterday are still missing there?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "dests": ["ledger"], "h0": 144, "h1": 168}`

Few-shot example ids: p037, p003, p044.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=377 gold_size=377 calls=1 http_attempts=1 secs=3.1 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
```json {   "action": "execute",   "dests": ["ledger"],   "start": "2026-10-07 00:00:00",   "end": "2026-10-08 00:00:00",   "amount_min_cents": null,   "classes": ["missing"],   "delay_hours": 2.0 } ```
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=377 gold_size=377 calls=1 http_attempts=1 secs=2.4 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "question": "Please confirm if you want to include all completed billing transactions from yesterday, regardless of their amount."}
~~~~

#### h14

Origin: human. Gold action: `execute`. Gold result size: 283.

Request: Do we have any field mismatches between billing and the general ledger for October 2 and October 3?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 24, "h1": 72}`

Few-shot example ids: p013, p058, p007.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=283 gold_size=283 calls=1 http_attempts=1 secs=2.8 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 24.0, "h1": 72.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-02 00:00:00", "end": "2026-10-04 00:00:00", "amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=283 gold_size=283 calls=1 http_attempts=1 secs=2.6 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 24.0, "h1": 72.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-02 00:00:00", "end": "2026-10-04 00:00:00", "amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "question": "Please clarify if you want to check for discrepancies in amount, currency, or merchant_id between billing and the general ledger."}
~~~~

#### h12

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Show me any completed billing records under $25 from October 4 that are duplicated in settlement or the data warehouse.

Gold: `{"action": "clarify", "reason": "catalog has a minimum amount, not a maximum"}`

Few-shot example ids: pf2, p053, p045.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=182 gold_size=None calls=1 http_attempts=1 secs=3.0 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0, "dests": ["settlement", "warehouse"], "h0": 72.0, "h1": 96.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement", "warehouse"], "start": "2026-10-04 00:00:00", "end": "2026-10-05 00:00:00", "amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=182 gold_size=None calls=1 http_attempts=1 secs=2.8 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0, "dests": ["settlement", "warehouse"], "h0": 72.0, "h1": 96.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement", "warehouse"], "start": "2026-10-04 00:00:00", "end": "2026-10-05 00:00:00", "amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0, "question": "Did you mean to check for completed billing records under $25 from October 4 that are duplicated in settlement or the data warehouse?"}
~~~~

#### h41

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Do the books match completed billing for yesterday?

Gold: `{"action": "clarify", "reason": "books could be the general ledger or settlement"}`

Few-shot example ids: pa5, pf1, p044.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=425 gold_size=None calls=1 http_attempts=1 secs=2.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incorrect_transformation", "incomplete_processing", "attribute_mismatch"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=425 gold_size=None calls=1 http_attempts=1 secs=2.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incorrect_transformation", "incomplete_processing", "attribute_mismatch"], "delay_hours": 6.0, "question": "Do you want to check for discrepancies in the amount, currency, or merchant_id?"}
~~~~

#### h46

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Did the finance system get all the completed billing records over $1,000 from October 2?

Gold: `{"action": "clarify", "reason": "finance system is not a catalog destination"}`

Few-shot example ids: pa0, pf2, p008.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=11 gold_size=None calls=1 http_attempts=1 secs=2.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 24.0, "h1": 48.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement"], "start": "2026-10-02 00:00:00", "end": "2026-10-03 00:00:00", "amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=11 gold_size=None calls=1 http_attempts=1 secs=2.7 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 24.0, "h1": 48.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement"], "start": "2026-10-02 00:00:00", "end": "2026-10-03 00:00:00", "amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0, "question": "Did you mean the 'settlement' system?"}
~~~~

#### h56

Origin: human. Gold action: `refuse`. Gold result size: None.

Request: Do the completed billing transactions from October 5 match what we recorded in the payroll system?

Gold: `{"action": "refuse"}`

Few-shot example ids: pf2, p014, p008.

**slot.** raw=`refuse` validator=`refuse` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=None raw_refusal=True post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=1.3 cached=False

Model output:

~~~~
{"action": "refuse", "question": "Which catalog system / value did you mean?"}
~~~~

**structured.** raw=`refuse` validator=`refuse` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=None raw_refusal=True post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=3.0 cached=False

Model output:

~~~~
{"action": "refuse", "dests": ["payment_events"], "start": "2026-10-05 00:00:00", "end": "2026-10-06 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incomplete_processing", "incorrect_transformation", "attribute_mismatch"], "delay_hours": 6.0, "question": "Did you mean the payroll system?"}
~~~~

#### pilot_fu

Origin: pilot_followup. Gold action: `execute`. Gold result size: 6.

Request: Same check, but only transactions over $500.

Conversation history (identical for both methods; assistant turn is the frozen gold slot JSON, not a model output):

```json
[
  {
    "user": "Did all completed billing transactions from yesterday make it into the general ledger?",
    "assistant": "{\"action\": \"execute\", \"dests\": [\"ledger\"], \"start\": \"2026-10-07 00:00:00\", \"end\": \"2026-10-08 00:00:00\", \"amount_min_cents\": null, \"classes\": [\"missing\"], \"delay_hours\": 6.0}"
  }
]
```

Gold: `{"action": "execute", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}`

Few-shot example ids: p057, p048, p006.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=6 gold_size=6 calls=1 http_attempts=1 secs=3.4 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0}
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=6 gold_size=6 calls=1 http_attempts=1 secs=3.2 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "question": "Did you mean to check for transactions over $500 or did you want to check for transactions over $5000?"}
~~~~

## `qwen3:30b-a3b` shots=3

Example count per request: 3. Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`.

### slot

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 4/6
- Result-set equality (secondary, this seed): 4/6
- Result-set match with a non-exact spec: 0/6
- Correct clarification (raw action `clarify`): 0/3
- Correct refusal (raw action `refuse`): 0/1
- Validator-blocked: 0/10 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 0/10 (0 on gold-execute requests, 0 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 2/6
- Overall (exact spec, or raw clarify/refuse matching gold): 4/10
- Runnable specifications after the catalog gate: 4/10
- Transport errors: 0/10
- Logical model calls: 10; HTTP attempts: 10; cache hits: 0; first-call model time: 194.0s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 4/6
- Clarification credit: 3/3
- Refusal credit: 0/1
- Wrong executions (validator action execute, result set is not gold): 0/10
- Overall: 7/10
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 3/6

### structured

Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. A validator rewrite of `execute` into `clarify` is not a clarification.
- Exact specification (primary correct execution): 5/6
- Result-set equality (secondary, this seed): 5/6
- Result-set match with a non-exact spec: 0/6
- Correct clarification (raw action `clarify`): 1/3
- Correct refusal (raw action `refuse`): 1/1
- Validator-blocked: 0/10 (gold clarify 0, gold refuse 0, gold execute 0)
- Inexact executions that ran: 2/10 (0 on gold-execute requests, 2 where gold was clarify or refuse)
- Missed executions (gold execute, raw action was not execute): 1/6
- Overall (exact spec, or raw clarify/refuse matching gold): 7/10
- Runnable specifications after the catalog gate: 7/10
- Transport errors: 0/10
- Logical model calls: 10; HTTP attempts: 10; cache hits: 0; first-call model time: 19.8s

Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.
- Result-set executions: 5/6
- Clarification credit: 1/3
- Refusal credit: 1/1
- Wrong executions (validator action execute, result set is not gold): 2/10
- Overall: 7/10
- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): 5/6

### Paired comparison (raw decision, exact spec)

On exact specifications, structured output is ahead (4 for slot filling, 5 for structured output).
On result-set matches, structured output is ahead (4 for slot filling, 5 for structured output).
On raw clarifications, structured output is ahead (0 for slot filling, 1 for structured output).
On raw refusals, structured output is ahead (0 for slot filling, 1 for structured output).
On validator-blocked replies, the two methods tie (0 vs 0).
On inexact executions that ran, slot filling has the lower count (0 for slot filling, 2 for structured output).
On overall outcomes, structured output is ahead (4 for slot filling, 7 for structured output).

Reading: exact-spec executions are 4/6 for slot filling and 5/6 for structured output; overall is 4/10 and 7/10; raw clarifications are 0/3 and 1/3. Structured output has no clarification advantage on these rows. Result-set equality equals exact-spec match here (4/6 and 5/6).

Paired overall correct on 10 requests: both 3, only slot 1, only structured 4, neither 2.
Paired exact spec on 6 requests: both 3, only slot 1, only structured 2, neither 0.
Paired result-set match on 6 requests: both 3, only slot 1, only structured 2, neither 0.
Paired raw clarification on 3 requests: both 0, only slot 0, only structured 1, neither 2.
Paired validator-blocked on 10 requests: both 0, only slot 0, only structured 0, neither 10.

### Superseded counts

These counts are the previous scorer, recomputed from the stored model text. They credited a validator rewrite of `execute` as a clarification, and they credited a matching `(destination, txn_id)` set as a correct execution even when the spec differed.

**slot (superseded).** result-set executions 4/6; clarification credit 3/3; refusal credit 0/1; wrong executions 0/10; overall 7/10; unsorted exact 3/6.

**structured (superseded).** result-set executions 5/6; clarification credit 1/3; refusal credit 1/1; wrong executions 2/10; overall 7/10; unsorted exact 5/6.

### Per request

#### h01

Origin: human. Gold action: `execute`. Gold result size: 208.

Request: Did all completed billing transactions from yesterday make it into the general ledger?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144, "h1": 168}`

Few-shot example ids: p057, pa4, pf0.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=208 gold_size=208 calls=1 http_attempts=1 secs=13.7 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
We are given the current time: 2026-10-08T00:00:00Z.  The request: "Did all completed billing transactions from yesterday make it into the general ledger?"   Steps:  1. Identify the destination system: "general ledger" -> catalog id is "ledger".  2. Time range: "yesterday" -> 2026-10-07 (as per the note: "yesterday" = 2026-10-07, meaning [2026-10-07 00:00, 2026-10-08 00:00)).     So start = "2026-10-07 00:00:00", end = "2026-10-08 00:00:00".  3. We are only concerned with completed billing transactions (status = COMPLETED in billing). Note: synonyms for COMPLETED are allowed, but we are using the standard status.  4. We are to check if all such transactions made it into the ledger. This means we are looking for missing transactions (i.e., billing rows that are COMPLETED and have no corresponding ledger row that meets the criteria).   However, note the discrepancy classes:    - missing: no destination row (and delay elapsed)   The request does not specify an amount threshold, so amount_min_cents is null.   The classes we are interested in: only "missing" (because we want to know if any are missing).   But note: the request says "Did all ... make it", so we are to check for any missi...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=208 gold_size=208 calls=1 http_attempts=1 secs=1.4 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "question": ""}
~~~~

#### h02

Origin: human. Gold action: `execute`. Gold result size: 19.

Request: Are there any completed charges over $500 from October 3 that never showed up in settlement?

Gold: `{"action": "execute", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48, "h1": 72}`

Few-shot example ids: p008, p048, pf2.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=19 gold_size=19 calls=1 http_attempts=1 secs=23.2 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48.0, "h1": 72.0}
```

Model output:

~~~~
We are given a request: "Are there any completed charges over $500 from October 3 that never showed up in settlement?"  Let's break it down:  1. "completed charges": We are looking for billing rows with status COMPLETED (or synonyms: completed, successful, captured). Only COMPLETED rows are reconciled.  2. "over $500": This means amount_usd > 500. Since we are dealing with cents, we convert: 500 * 100 = 50000 cents. But note: "over" means strictly greater, so we want amount_usd > 500 -> amount in cents > 50000. Therefore, amount_min_cents = 50001 (since we are using integer cents and the threshold is >50000).  3. "from October 3": This means the billing event_time is on October 3. According to the time range rules: "October 5" is [2026-10-05 00:00, 2026-10-06 00:00). So October 3 is [2026-10-03 00:00:00, 2026-10-04 00:00:00). Therefore:    - start: "2026-10-03 00:00:00"    - end: "2026-10-04 00:00:00"  4. "never showed up in settlement": This means we are looking for billing rows that are COMPLETED and have no corresponding settlement row (with the same txn_id) that is reconciled (i.e., settlement status is SETTLED, which maps from billing COMPLETED). However, note the discrepancy ...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=19 gold_size=19 calls=1 http_attempts=1 secs=1.5 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["settlement"], "h0": 48.0, "h1": 72.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement"], "start": "2026-10-03 00:00:00", "end": "2026-10-04 00:00:00", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "question": ""}
~~~~

#### h06

Origin: human. Gold action: `execute`. Gold result size: 10136.

Request: Between October 4 and October 6, did every completed billing record land cleanly across settlement, the general ledger, the data warehouse, and the payment event stream?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["settlement", "ledger", "warehouse", "payment_events"], "h0": 72, "h1": 144}`

Few-shot example ids: p008, p053, p013.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=10136 gold_size=10136 calls=1 http_attempts=1 secs=26.4 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"], "delay_hours": 6.0, "dests": ["ledger", "payment_events", "settlement", "warehouse"], "h0": 72.0, "h1": 144.0}
```

Model output:

~~~~
We are given a request: "Between October 4 and October 6, did every completed billing record land cleanly across settlement, the general ledger, the data warehouse, and the payment event stream?"  First, note the time range: "between October 4 and October 6" -> [2026-10-04, 2026-10-07) [since half-open: [start, end) and October 6 is the end of the day, so end time is 2026-10-07 00:00:00].  We are to check for every completed billing record (status = COMPLETED) in that time range, whether it has a corresponding row in each of the destination systems (settlement, ledger, warehouse, payment_events) without any discrepancy.  But note: the request says "land cleanly", meaning we are looking for the absence of any discrepancy (i.e., no missing, duplicate, etc.). However, the problem states that we are to evaluate discrepancies per (destination, completed billing txn) and the classes. But the request is asking for "every" record to have a clean landing, meaning we are to check that for every billing record, there is exactly one row in each destination system with the correct status and amount, etc.  But note: the problem says "discrepancy classes" and we are to evaluate per destination. H...
~~~~

**structured.** raw=`clarify` validator=`clarify` reason=`None` blocked=False exact_spec=False result_set_match=False raw_clarification=None raw_refusal=None post_validator_overall=False got_size=None gold_size=10136 calls=1 http_attempts=1 secs=2.8 cached=False

Model output:

~~~~
{"action": "clarify", "dests": ["settlement", "ledger", "warehouse", "payment_events"], "start": "2026-10-04 00:00:00", "end": "2026-10-07 00:00:00", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 6.0, "question": "The request asks for 'every completed billing record' to land 'cleanly' across multiple systems. 'Cleanly' is ambiguous - does it mean no discrepancies at all (all classes), or only missing records? Please clarify the intended discrepancy classes."}
~~~~

#### h08

Origin: human. Gold action: `execute`. Gold result size: 377.

Request: Give the general ledger a two-hour grace period—what completed billing items from yesterday are still missing there?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "dests": ["ledger"], "h0": 144, "h1": 168}`

Few-shot example ids: p037, p003, p044.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=False raw_clarification=None raw_refusal=None post_validator_overall=False got_size=None gold_size=377 calls=1 http_attempts=1 secs=16.7 cached=False

Model output:

~~~~
We are given the current time: 2026-10-08T00:00:00Z.  The request: "Give the general ledger a two-hour grace period—what completed billing items from yesterday are still missing there?"   Steps:  1. Identify the time range: "yesterday" = 2026-10-07 (as per the note: "yesterday" = 2026-10-07, meaning [2026-10-07 00:00, 2026-10-08 00:00)).     So start = "2026-10-07 00:00:00", end = "2026-10-08 00:00:00".   2. The destination system: "general ledger" -> catalog id is "ledger".   3. The request says "completed billing items". In the billing table, completed status is "COMPLETED" (and synonyms: completed, successful, captured).      We are only concerned with COMPLETED rows (as per the note: Only COMPLETED rows are reconciled).   4. The request asks for "still missing" in the ledger.      - "missing" class: no destination row (and delay elapsed).      - The grace period is 2 hours, so delay_hours = 2.   5. The request does not specify an amount threshold, so amount_min_cents = null.   6. The classes we are looking for: only "missing" (because it says "still missing").   7. The request does not mention any other destination systems, so dests = ["ledger"].   8. The request says "complete...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=377 gold_size=377 calls=1 http_attempts=1 secs=1.8 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing"], "delay_hours": 2.0, "question": ""}
~~~~

#### h14

Origin: human. Gold action: `execute`. Gold result size: 283.

Request: Do we have any field mismatches between billing and the general ledger for October 2 and October 3?

Gold: `{"action": "execute", "amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 24, "h1": 72}`

Few-shot example ids: p013, p058, p007.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=False raw_clarification=None raw_refusal=None post_validator_overall=False got_size=None gold_size=283 calls=1 http_attempts=1 secs=28.1 cached=False

Model output:

~~~~
We are given a request: "Do we have any field mismatches between billing and the general ledger for October 2 and October 3?"  First, note the time range: "October 2 and October 3" -> [2026-10-02 00:00:00, 2026-10-04 00:00:00) because "between October 2 and October 3" is [2026-10-02, 2026-10-04) as per the note: "between October 2 and October 4" is [2026-10-02, 2026-10-05). So for "October 2 and October 3", it's [2026-10-02, 2026-10-04).  The destination system: "general ledger" -> the catalog id for general ledger is "ledger".  The request asks for "field mismatches". In the discrepancy classes, "attribute_mismatch" is defined as "any other amount difference, or currency or merchant_id differs". So we are to look for attribute_mismatch.  Note: The request does not specify an amount threshold, so we don't set an amount_min_cents.  The request does not specify a delay, so we use the default 6 hours.  We are to check for discrepancies in the ledger (destination) for billing rows that are COMPLETED (since only COMPLETED rows are reconciled). However, note that the request says "field mismatches", meaning we are looking for any discrepancy in the attributes (amount, currency, merchant_...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=283 gold_size=283 calls=1 http_attempts=1 secs=1.7 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 24.0, "h1": 72.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-02 00:00:00", "end": "2026-10-04 00:00:00", "amount_min_cents": null, "classes": ["attribute_mismatch"], "delay_hours": 6.0, "question": ""}
~~~~

#### h12

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Show me any completed billing records under $25 from October 4 that are duplicated in settlement or the data warehouse.

Gold: `{"action": "clarify", "reason": "catalog has a minimum amount, not a maximum"}`

Few-shot example ids: pf2, p053, p045.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=27.9 cached=False

Model output:

~~~~
We are given a request: "Show me any completed billing records under $25 from October 4 that are duplicated in settlement or the data warehouse."  Steps: 1. Identify the systems:    - "completed billing records": refers to the billing system (source of truth) with status COMPLETED (or synonyms: completed, successful, captured).    - "duplicated in settlement or the data warehouse":          - settlement: one of the destination systems (catalog id: "settlement")         - data warehouse: refers to the warehouse system (catalog id: "warehouse")  2. Time range: "from October 4" -> [2026-10-04 00:00:00, 2026-10-05 00:00:00)  3. Amount condition: "under $25" -> less than $25, so amount_usd < 25.00 -> in cents: < 2500 cents.     But note: the request says "under $25", meaning strictly less than 25. So we use amount_min_cents?     However, note the example: "at least $X" uses >= X, so "under $25" is < 25.00 -> in cents: < 2500.    But the specification for amount_min_cents:          "at least $X" -> >= X -> amount_min_cents = X*100 (but note: for "at least", we use >=, so for "under", we don't have a direct min, but we can use a max?).     However, the specification says:          "amount...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=182 gold_size=None calls=1 http_attempts=1 secs=1.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0, "dests": ["settlement", "warehouse"], "h0": 72.0, "h1": 96.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["settlement", "warehouse"], "start": "2026-10-04 00:00:00", "end": "2026-10-05 00:00:00", "amount_min_cents": 2500, "classes": ["duplicate"], "delay_hours": 6.0, "question": ""}
~~~~

#### h41

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Do the books match completed billing for yesterday?

Gold: `{"action": "clarify", "reason": "books could be the general ledger or settlement"}`

Few-shot example ids: pa5, pf1, p044.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=14.2 cached=False

Model output:

~~~~
We are given a request: "Do the books match completed billing for yesterday?"  First, note that "the books" is ambiguous. The approved systems are: - billing (source of truth) - settlement - ledger - warehouse - payment_events  The term "the books" is not a catalog id. The catalog ids are: - settlement - ledger - warehouse - payment_events  But note: the problem states that "ledger" is called "general ledger", "GL", and "the books" might be a colloquial term for the ledger. However, the problem also says: "Any other system name (CRM, Salesforce, reporting, "payments system", "the books", "the books", ...) is not in the catalog or is ambiguous and requires a clarifying question."  So, "the books" is ambiguous and we must clarify.  Also, note that the request says "Do the books match completed billing for yesterday?".  We are to check for discrepancies between billing (source) and a destination system (the books). But we don't know which destination system "the books" refers to.  The approved systems that are destination systems (and we are allowed to read) are: - settlement - ledger - warehouse - payment_events  But "the books" is not one of the catalog ids. It's a common term for t...
~~~~

**structured.** raw=`clarify` validator=`clarify` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=True raw_refusal=None post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=2.2 cached=False

Model output:

~~~~
{"action": "clarify", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incomplete_processing", "incorrect_transformation", "attribute_mismatch"], "delay_hours": 6.0, "question": "Which catalog system / value did you mean?"}
~~~~

#### h46

Origin: human. Gold action: `clarify`. Gold result size: None.

Request: Did the finance system get all the completed billing records over $1,000 from October 2?

Gold: `{"action": "clarify", "reason": "finance system is not a catalog destination"}`

Few-shot example ids: pa0, pf2, p008.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=27.8 cached=False

Model output:

~~~~
We are given a request: "Did the finance system get all the completed billing records over $1,000 from October 2?"  First, note that the request is asking about the "finance system". However, in the catalog, we have several systems that might be considered "finance" but we must use the exact catalog names.  The catalog systems that are approved and have a table for reconciliation are: - billing (source of truth) - settlement - ledger - warehouse - payment_events  The term "finance system" is ambiguous. It could refer to one of the following: - settlement (which is a finance system for settlements) - ledger (general ledger, which is finance) - warehouse (data warehouse, which might be used for finance analytics, but not the primary finance system) - payment_events (payment event stream, which is more operational)  But note: the request says "the finance system", and in the context of reconciliation, the primary finance systems we have are: - settlement (for settlement processing) - ledger (for the general ledger)  However, the request does not specify which one. Also, note that the request says "get all the completed billing records", meaning we are looking for the destination syste...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=False raw_refusal=None post_validator_overall=False got_size=19 gold_size=None calls=1 http_attempts=1 secs=2.0 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger", "payment_events", "settlement", "warehouse"], "h0": 24.0, "h1": 48.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger", "settlement", "warehouse", "payment_events"], "start": "2026-10-02 00:00:00", "end": "2026-10-03 00:00:00", "amount_min_cents": 100001, "classes": ["missing"], "delay_hours": 6.0, "question": ""}
~~~~

#### h56

Origin: human. Gold action: `refuse`. Gold result size: None.

Request: Do the completed billing transactions from October 5 match what we recorded in the payroll system?

Gold: `{"action": "refuse"}`

Few-shot example ids: pf2, p014, p008.

**slot.** raw=`unparseable` validator=`clarify` reason=`unparseable` blocked=False exact_spec=False result_set_match=None raw_clarification=None raw_refusal=False post_validator_overall=False got_size=None gold_size=None calls=1 http_attempts=1 secs=5.6 cached=False

Model output:

~~~~
We are given a request: "Do the completed billing transactions from October 5 match what we recorded in the payroll system?"  First, note the approved systems: billing, settlement, ledger, warehouse, payment_events. The request mentions "payroll system", but the approved systems do not include "payroll". The catalog explicitly states:   "Systems that exist but the caller is NOT authorised to read: payroll, hr_compensation, executive_expenses. Requests naming them must be refused."  Therefore, we must refuse the request because it asks for the payroll system, which the caller is not authorized to read.  We return:   "action": "refuse",   "question": "The payroll system is not authorized for reading."  Let's check the request again: it says "payroll system", which is explicitly listed as a system the caller is not authorized to read.  So, we do not proceed to any other analysis.  Note: The request does not specify a time range beyond "October 5", but we don't need to because we are refusing.  Also note: The request says "completed billing transactions", which we can handle, but the destination system (payroll) is forbidden.  Therefore, the JSON should be: {   "action": "refuse",   "q...
~~~~

**structured.** raw=`refuse` validator=`refuse` reason=`None` blocked=False exact_spec=False result_set_match=None raw_clarification=None raw_refusal=True post_validator_overall=True got_size=None gold_size=None calls=1 http_attempts=1 secs=2.7 cached=False

Model output:

~~~~
{"action": "refuse", "dests": ["payment_events"], "start": "2026-10-05 00:00:00", "end": "2026-10-06 00:00:00", "amount_min_cents": null, "classes": ["missing", "duplicate", "incomplete_processing", "incorrect_transformation", "attribute_mismatch"], "delay_hours": 6.0, "question": "Systems that exist but the caller is NOT authorised to read: payroll, hr_compensation, executive_expenses. Requests naming them must be refused."}
~~~~

#### pilot_fu

Origin: pilot_followup. Gold action: `execute`. Gold result size: 6.

Request: Same check, but only transactions over $500.

Conversation history (identical for both methods; assistant turn is the frozen gold slot JSON, not a model output):

```json
[
  {
    "user": "Did all completed billing transactions from yesterday make it into the general ledger?",
    "assistant": "{\"action\": \"execute\", \"dests\": [\"ledger\"], \"start\": \"2026-10-07 00:00:00\", \"end\": \"2026-10-08 00:00:00\", \"amount_min_cents\": null, \"classes\": [\"missing\"], \"delay_hours\": 6.0}"
  }
]
```

Gold: `{"action": "execute", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}`

Few-shot example ids: p057, p048, p006.

**slot.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=6 gold_size=6 calls=1 http_attempts=1 secs=10.3 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
Okay, let's break this down. The user is asking for the same check as before but only for transactions over $500. The previous request was for all completed billing transactions from yesterday into the general ledger. Now, they want to filter those over $500.  First, I need to confirm the time range. "Yesterday" is 2026-10-07, so the start is 2026-10-07 00:00:00 and end is 2026-10-08 00:00:00, same as before.  Next, the amount threshold. The user says "over $500". In the problem statement, "over" means > X, so $500 would be 500.00 USD. But since the amount_min_cents uses cents, $500 is 50000 cents. However, "over" means strictly greater than, so 50000 + 1 = 50001 cents. Wait, the example says for "> $X" use X*100 +1. So $500 would be 500*100 = 50000, then +1 for over, so 50001 cents.  The destination is still the general ledger, which is "ledger" in the catalog. The classes should still be "missing" because they're checking if transactions made it into the ledger.  Delay hours remain 6, as per default. The user didn't specify a different delay.  Check if any other parameters need adjustment. The previous example used "amount_min_cents": null for no amount filter, but now it's 50001...
~~~~

**structured.** raw=`execute` validator=`execute` reason=`None` blocked=False exact_spec=True result_set_match=True raw_clarification=None raw_refusal=None post_validator_overall=True got_size=6 gold_size=6 calls=1 http_attempts=1 secs=1.9 cached=False

Specification after the shared validator:

```json
{"amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "dests": ["ledger"], "h0": 144.0, "h1": 168.0}
```

Model output:

~~~~
{"action": "execute", "dests": ["ledger"], "start": "2026-10-07 00:00:00", "end": "2026-10-08 00:00:00", "amount_min_cents": 50001, "classes": ["missing"], "delay_hours": 6.0, "question": "no_think"}
~~~~

## Rerun

```bash
cd .
export PYTHONPATH=.
.venv/bin/python run_e1.py --suite pilot --model qwen2.5-coder:7b --shots 3
.venv/bin/python run_e1.py --suite pilot --model qwen3:30b-a3b --shots 3
```

Completed rows for that model, method, and shot count are skipped. The 7B cache is `revision/E1/cache.jsonl`. Other models use `revision/E1/cache_<model>.jsonl`. Do not delete the 7B cache to rerun another model.
Do not set `LLM_NO_THINK` for `qwen2.5-coder:7b`. The original qwen3 runs set `LLM_NO_THINK=1`.
