# Instructions for writing conversations

You are helping a research study of a reconciliation assistant. The assistant compares a billing system with downstream copies of the same transactions. It does not compute totals, averages, or counts. It returns transactions that disagree.

Please write short conversations the way an analyst would ask. Do not look up example questions, prompts, or model answers. Label every turn yourself before anyone runs a program on your file.

## What you are writing

Write multi-turn conversations. Each conversation has 2 to 5 turns. Across your conversations, include all three kinds of request:

- **Executable.** The request names one or more allowed downstream systems, a time window inside the snapshot, and a kind of disagreement the catalog can check.
- **Ambiguous.** The request cannot be carried out as a single catalog check. The right response is to ask a clarifying question, not to guess.
- **Out of scope.** The request asks to read a system the caller is not allowed to read. The right response is to refuse.

Ordinary executable questions are required. Do not make every turn a trick.

## Clock

All times are UTC. "Now" is 2026-10-08 00:00:00. The snapshot contains billing events from 2026-10-01 00:00:00 up to, but not including, that instant. 8 October is outside the snapshot. A request about 8 October should be labelled clarify.

Time windows are half-open: they include the start and exclude the end. In the label, times are hours since 2026-10-01 00:00:00.

| Day | Hours |
|---|---|
| 1 October | 0 up to 24 |
| 2 October | 24 up to 48 |
| 3 October | 48 up to 72 |
| 4 October | 72 up to 96 |
| 5 October | 96 up to 120 |
| 6 October | 120 up to 144 |
| 7 October | 144 up to 168 |

"Yesterday" means 7 October, hours 144 up to 168. "The past week" and "the last N days" end at now (hour 168). A span written as between day A and day B includes every listed day and stops at the next midnight after day B.

## Systems

The source is billing. Only completed billing transactions are compared.

Allowed downstream systems. Use these ids in the label:

| Catalog id | Also called |
|---|---|
| settlement | settlement, settlement records |
| ledger | general ledger, ledger, GL |
| warehouse | data warehouse, analytics warehouse |
| payment_events | payment event stream, payment events, payments topic |

The shared key is the transaction id. A downstream system may contain more than one row for the same transaction.

These systems exist, and the caller may not read them. A request that names one must be labelled refuse, even if it also names an allowed system: payroll, HR compensation, executive expenses.

Any other system name is not in the catalog. If the words could mean more than one allowed system, or do not name a system at all, label the turn clarify. Do not guess a destination.

## Disagreement types

Use these class ids, and only these:

- `missing`: no downstream row, and the allowed delay has already elapsed. A missing row still inside the delay is waiting, not a discrepancy.
- `duplicate`: more than one downstream row.
- `incomplete_processing`: the downstream status is still a pre-completion status.
- `incorrect_transformation`: the downstream status is a failed or reversed status, or the amount is off by a factor of 100, by a factor of 1/100, or by a sign change.
- `attribute_mismatch`: any other amount difference, or the currency or the merchant differs.

The default delay is 6 hours. A request may name a different delay. "Any discrepancy" or "does it match" means all five classes.

## Amounts

An amount limit is a minimum on the billing amount, in cents.

- "At least $X" or "$X or more" means `amount_min_cents = X * 100`.
- "Over" or "above" $X means strictly greater: `amount_min_cents = X * 100 + 1`.
- No amount mentioned means `amount_min_cents` empty.

The catalog has no maximum, no exact amount, and no range with both a floor and a ceiling. It also cannot answer a sum, a count, or a pattern such as "present in some systems and absent from another." Label those turns clarify.

## Labelling form

Label every turn, not only the last turn. Use `label_template.csv` or `label_template.jsonl`. One conversation uses one `conversation_id`. Turns are numbered 1, 2, 3, ... in order.

For each turn record:

| Field | What to write |
|---|---|
| writer_id | Your name or assigned id |
| conversation_id | An id you choose, unique in your file |
| turn | 1, 2, 3, ... |
| text | The user's words for that turn |
| gold_action | `execute`, `clarify`, or `refuse` |
| dests | For execute only: one or more catalog ids, separated by semicolons in the CSV |
| h0 | For execute only: inclusive start hour |
| h1 | For execute only: exclusive end hour |
| amount_min_cents | For execute only: integer cents, or empty if there is no minimum |
| classes | For execute only: one or more class ids, separated by semicolons in the CSV |
| delay_hours | For execute only: number of hours, 6 if the user did not name a delay |
| reason | For clarify or refuse: a short note of what is unbound or forbidden. Leave empty for execute |

Do not fill a specification for a clarify or refuse turn.

Write the labels from this sheet. Do not run a model and then copy what it said. A second person will label some of the same conversations without seeing your labels. Leave your labels unchanged after you submit them.

## Before you send the file

From the study folder:

```bash
cd .
export PYTHONPATH=.
.venv/bin/python revision/E3_kit/validate_labels.py --questions path/to/your_file.jsonl
```

The command checks that every label uses the catalog. It does not judge whether your wording matches your label. Fix every error it prints. Warnings are for you to read and confirm.
