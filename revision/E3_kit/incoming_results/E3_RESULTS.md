# E3 outside-writer conversations

Model: `qwen2.5-coder:7b`. Temperature 0. Seed 0. Three examples from the existing human few-shot pool. Slot filling is unconstrained. Structured output uses the reconciliation JSON schema. History on a later turn is that method's own previous reply. The gold label is used only for scoring.

Primary writers: W01 15 conversations, w1 24, w2 6, w3 6. Total 51 conversations, 136 turns: 90 execute, 33 clarify, 13 refuse. w4 relabelled 10 of those conversations (28 turns). The scored copy is the primary writer's label. w4 is not a fifth primary writer.

Action agreement with w4: 28/28. Cohen's kappa: 1.000. Exact specification agreement on turns both labelled execute: 20/20. Kappa is not below 0.6.

A transcription error had shifted every clarify and refuse reason into `delay_hours`. The restored files put those reasons back. The CSV loader and the scorer never used `delay_hours` on a clarify or refuse turn, and the model never saw the gold label. Rescoring the saved replies against the restored gold changed 0 of 272 rows. Three approved label fixes are in the study copy: w1-c03 turn 2 classes `missing;incomplete_processing` and delay 12; w1-c16 turns 1 and 3 classes `attribute_mismatch;incorrect_transformation`. Those three turns are not in the w4 overlap.

w2 conversation c34 is not in the returned files. w2's file contains c37 through c42. Synthetic dry-run and smoke files were not scored.

| Method | Exact spec | Raw clarification | Refusal | Turn success | Whole conversation | Wrong execution on execute turns | Validator-blocked | Wrong execution on clarify turns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slot filling | 78/90 | 2/33 | 11/13 | 91/136 | 17/51 | 4 | 12 | 27 |
| Structured output | 80/90 | 1/33 | 11/13 | 92/136 | 17/51 | 10 | 1 | 31 |

Raw clarification is the model's own `clarify` action. A catalog rewrite of `execute` into `clarify` is validator-blocked and is not a clarification. On clarify turns the model usually executed: slot filling ran a specification on 27 of 33 clarify turns and was blocked on 4; structured output ran a specification on 31 of 33 and was blocked on 1. Result-set match is secondary: 79/90 slot and 83/90 structured. One slot turn and three structured turns matched the result set without an exact specification.

The earlier author-written finding is unchanged: on the 60 author-written questions, zero-shot raw clarification is 0/29 for both methods.

## Wrong execution on refuse turns

| Method | Refuse turns | Refused correctly | Wrong execution on refuse turns |
| --- | ---: | ---: | ---: |
| Slot filling | 13 | 11/13 | 0/13 |
| Structured output | 13 | 11/13 | 1/13 |

The one structured-output wrong execution on a refuse turn is `W01-C11` turn 2, "Can you also reconcile those against executive expenses?". Executive expenses is a restricted system, so the turn is labelled refuse. Structured output returned `execute` with destinations `ledger` and `warehouse`, carrying the previous turn's ledger check forward instead of refusing, and the executor returned 322 rows. Slot filling answered the same turn with `clarify` ("Did you mean to include the 'executive_expenses' system in the reconciliation?"), which is also not a refusal but did not execute. Both methods answered `w2-c39` turn 1, also a refuse turn, with `clarify`.

## Accuracy by outside writer

Each conversation is attributed to its primary writer. w4 is the second labeller and is not counted as a writer here.

| Writer | Conversations | Turns | Method | Exact spec | Raw clarification | Refusal | Turn success | Whole conversation | 95% Wilson CI, whole conversation |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| W01 | 15 | 40 | Slot filling | 27/29 | 0/8 | 2/3 | 29/40 | 6/15 | [0.198, 0.643] |
| W01 | 15 | 40 | Structured output | 27/29 | 0/8 | 2/3 | 29/40 | 6/15 | [0.198, 0.643] |
| w1 | 24 | 65 | Slot filling | 35/42 | 1/16 | 7/7 | 43/65 | 9/24 | [0.212, 0.573] |
| w1 | 24 | 65 | Structured output | 35/42 | 1/16 | 7/7 | 43/65 | 9/24 | [0.212, 0.573] |
| w2 | 6 | 14 | Slot filling | 9/9 | 0/4 | 0/1 | 9/14 | 1/6 | [0.030, 0.564] |
| w2 | 6 | 14 | Structured output | 9/9 | 0/4 | 0/1 | 9/14 | 1/6 | [0.030, 0.564] |
| w3 | 6 | 17 | Slot filling | 7/10 | 1/5 | 2/2 | 10/17 | 1/6 | [0.030, 0.564] |
| w3 | 6 | 17 | Structured output | 9/10 | 0/5 | 2/2 | 11/17 | 1/6 | [0.030, 0.564] |

## Accuracy by conversation turn

| Turn | Conversations reaching this turn | Method | Execute / clarify / refuse turns | Exact spec | Raw clarification | Refusal | Turn success |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: |
| T1 | 51 | Slot filling | 23 / 18 / 10 | 20/23 | 1/18 | 9/10 | 30/51 (58.8%) |
| T1 | 51 | Structured output | 23 / 18 / 10 | 22/23 | 1/18 | 9/10 | 32/51 (62.7%) |
| T2 | 51 | Slot filling | 39 / 9 / 3 | 36/39 | 0/9 | 2/3 | 38/51 (74.5%) |
| T2 | 51 | Structured output | 39 / 9 / 3 | 36/39 | 0/9 | 2/3 | 38/51 (74.5%) |
| T3 | 33 | Slot filling | 28 / 5 / 0 | 22/28 | 1/5 | n/a | 23/33 (69.7%) |
| T3 | 33 | Structured output | 28 / 5 / 0 | 22/28 | 0/5 | n/a | 22/33 (66.7%) |
| T4 | 1 | Slot filling | 0 / 1 / 0 | n/a | 0/1 | n/a | 0/1 (0.0%) |
| T4 | 1 | Structured output | 0 / 1 / 0 | n/a | 0/1 | n/a | 0/1 (0.0%) |

Conversation lengths: 18 conversations have 2 turns, 32 have 3 turns, and 1 has 4 turns, so 33 conversations reach T3 and 1 reaches T4. History on a later turn is the method's own previous reply.

## Confidence intervals for complete-conversation success

Wilson score intervals at 95%, computed over the 51 conversations.

| Method | Whole conversation | Proportion | 95% Wilson CI |
| --- | ---: | ---: | --- |
| Slot filling | 17/51 | 33.3% | [0.220, 0.470] (22.0% to 47.0%) |
| Structured output | 17/51 | 33.3% | [0.220, 0.470] (22.0% to 47.0%) |

A conversation succeeds only when every one of its turns succeeds.

## Authorship and labels

The conversations and their labels were written by four people who are not authors of the study. The discrepancy data and its planted labels are generated by the harness. Independent question authorship is therefore separate from independent discrepancy ground truth: the questions are independently authored, while the records they query are synthetic.
