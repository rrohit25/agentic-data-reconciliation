# E3 outside-writer conversations

Model: `qwen2.5-coder:7b`. Temperature 0. Seed 0. Three examples from the existing human few-shot pool. Slot filling is unconstrained. Structured output uses the reconciliation JSON schema. History on a later turn is that method's own previous reply. The gold label is used only for scoring.

Primary writers: W01 15 conversations, w1 24, w2 6, w3 6. Total 51 conversations, 136 turns: 90 execute, 33 clarify, 13 refuse. w4 relabelled 10 of those conversations (28 turns). The scored copy is the primary writer's label. w4 is not a fifth primary writer.

Action agreement with w4: 28/28. Cohen's kappa: 1.000. Exact specification agreement on turns both labelled execute: 20/20. Kappa is not below 0.6.

A transcription error had shifted every clarify and refuse reason into `delay_hours`. The restored files put those reasons back. The CSV loader and the scorer never used `delay_hours` on a clarify or refuse turn, and the model never saw the gold label. Rescoring the saved replies against the restored gold changed 0 of 272 rows. Three approved label fixes are in the study copy: w1-c03 turn 2 classes `missing;incomplete_processing` and delay 12; w1-c16 turns 1 and 3 classes `attribute_mismatch;incorrect_transformation`. Those three turns are not in the w4 overlap.

w2 conversation c34 is not in the returned files. w2's file contains c37 through c42. No other outside-writer file was found under Downloads, Desktop, or this kit. Synthetic dry-run and smoke files were not scored.

| Method | Exact spec | Raw clarification | Refusal | Turn success | Whole conversation | Wrong execution on execute turns | Validator-blocked | Wrong execution on clarify turns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slot filling | 78/90 | 2/33 | 11/13 | 91/136 | 17/51 | 4 | 12 | 27 |
| Structured output | 80/90 | 1/33 | 11/13 | 92/136 | 17/51 | 10 | 1 | 31 |

Raw clarification is the model's own `clarify` action. A catalog rewrite of `execute` into `clarify` is validator-blocked and is not a clarification. On clarify turns the model usually executed: slot filling ran a specification on 27 of 33 clarify turns and was blocked on 4; structured output ran a specification on 31 of 33 and was blocked on 1. Result-set match is secondary: 79/90 slot and 83/90 structured. One slot turn and three structured turns matched the result set without an exact specification.

The earlier author-written finding is unchanged: on the 60 author-written questions, zero-shot raw clarification is 0/29 for both methods.
