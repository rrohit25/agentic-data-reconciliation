# Agreement protocol

Do this before any model run. The ingestion command will refuse the directory until the counts below are met.

## Who labels

At least three writers who are not authors and who have not seen the prompts, the few-shot examples, or the existing question set. Each writer labels the conversations they wrote.

A second writer then labels a shared subset without seeing the first writer's labels. At least 10 conversations must be labelled by two writers. The turn text must be identical. The second writer may disagree on the action or the specification. That disagreement is the agreement data.

## What is compared

Compare turns that share a conversation id, a turn number, and the same utterance.

1. Action agreement. The label is `execute`, `clarify`, or `refuse`. Report matches over overlapping turns, and Cohen's kappa for those three labels.
2. Specification agreement. On turns where both writers chose `execute`, report exact specification matches over those turns. Destinations and classes are sorted before comparison. Numbers are coerced. A different amount, window, delay, or class list is a disagreement.

## Command

```bash
cd .
export PYTHONPATH=.
.venv/bin/python revision/E3_kit/validate_labels.py --compare incoming/writer_a.jsonl incoming/writer_b.jsonl
```

Repeat for each pair of writers who labelled the same conversations. Record the printed counts in the study notes.

## How to read kappa

Kappa is `(agreement - chance) / (1 - chance)` on the three action labels. Report it next to the raw percent so a high percent is not mistaken for agreement above chance.

If kappa on the action label is below 0.6, the labels are not stable enough to score. Add overlap or revise the catalog sheet with the writers, then label again. Do not drop the low-agreement turns without saying so. Do not look at a model output to decide the frozen label.

## Freeze

After the writers agree a frozen label for every turn, put one frozen JSONL per conversation, or one file that contains each conversation once, into `revision/E3_kit/incoming/`. Keep the second-writer files in the same directory so the ingestion command can see that 10 conversations were double-labelled. The second copies must keep the same conversation id and the same turn text.

The frozen copy is the one the harness will score. Mark it by being the first file in lexicographic order for that conversation id, or put frozen copies in `incoming/frozen/` and second labels in `incoming/overlap/`. The ingestion command reads every JSONL and CSV in the directory you pass, including subdirectories only if you pass that folder. Use one flat directory.

Do not run the model until `ingest_study.py` prints the writer, conversation, and double-label counts and does not refuse.
