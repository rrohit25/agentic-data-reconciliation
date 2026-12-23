# Sample size and agreement

This note is for the people running the study. Do not send it to the outside writers in place of `WRITER_INSTRUCTIONS.md`. Writers should see the catalog instructions and the blank template only.

## Minimum sample

Use at least 3 writers who have not seen the model prompts, the few-shot examples, or the existing question set. Collect at least 30 conversations. Each conversation has 2 to 5 turns and the set as a whole includes executable, ambiguous, and out-of-scope requests.

Thirty conversations is the minimum, not a target to stop at if recruitment is still open. More conversations from the same three writers do not replace a missing writer: the point is that the wording is not one person's habits.

## Second labels

Before any model is run, a second person labels a shared subset without seeing the first labels. The shared subset should be at least 10 conversations, and larger if the schedule allows. The second person uses the same catalog sheet and the same utterance text.

Do not resolve disagreements by looking at a model output. The two people compare labels, record the disagreement, and agree a frozen label. The harness scores the frozen label only.

## What to report

Report two agreement numbers, both computed on the overlapping turns before models run.

1. **Action agreement.** The label is execute, clarify, or refuse. Report the percent of turns on which the two people chose the same action, and Cohen's kappa for that three-way label. `validate_labels.py --compare first.jsonl second.jsonl` prints both.
2. **Specification agreement, execute turns only.** On turns where both people chose execute, report the percent whose specifications match after sorting destination ids and class ids and coercing numbers. A mismatch on the amount, the window, the delay, or the class list is a disagreement even if the action matches.

In the study write-up, give the counts with denominators: writers, conversations, turns, overlapping turns, action agreements, and specification agreements. State kappa beside the percent agreement so a high raw percent is not mistaken for agreement above chance.

Kappa below 0.6 on the action label means the frozen labels are not yet stable. Add overlap or revise the catalog sheet before running models. Do not drop the low-agreement turns silently. Report them, then say how the frozen label was chosen.

## What the harness scores

`run_e3.py` runs each conversation through slot filling and through structured output. Each method sees its own previous reply as history, then the catalog gate, then the executor when the gate accepts a specification. The gold label is not shown to the model.

A turn is a success only under the corrected rule: the raw action matches a clarify or refuse gold label, or an execute gold label matches the specification exactly. A catalog rewrite of `execute` into `clarify` is validator-blocked. It is not a model clarification. A result-set match with a different specification is not a success.

A conversation is a success for a method only when every turn in it is a success for that method. Report conversations succeeded over conversations attempted, separately for each method.
