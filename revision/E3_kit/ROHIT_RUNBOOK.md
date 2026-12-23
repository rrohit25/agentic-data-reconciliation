# Runbook for the outside-writer study

Do these steps in order. Do not send writers the prompts, the few-shot examples, the existing question set, or the smoke file.

## 1. Recruit

Send `RECRUIT_MESSAGE.md` to at least three people who are not authors of this study and who have not seen the prompts. If they agree, send only:

- `WRITER_INSTRUCTIONS.md`
- `label_template.csv`
- `label_template.jsonl`

Ask each person for conversations of 2 to 5 turns, with executable, ambiguous, and out-of-scope requests across their set. The study minimum is 30 conversations in total, not 30 from each person.

## 2. Second labels

Pick at least 10 conversations. Give a second writer the turn text only, not the first writer's labels. They fill the same template. Keep the same `conversation_id` and the same turn text.

Follow `KAPPA_PROTOCOL.md`. Run:

```bash
cd .
export PYTHONPATH=.
.venv/bin/python revision/E3_kit/validate_labels.py --questions incoming/writer_a.jsonl
.venv/bin/python revision/E3_kit/validate_labels.py --compare incoming/writer_a.jsonl incoming/writer_b.jsonl
```

Record the agreement counts. If kappa on the action label is below 0.6, resolve the labels with the writers before going on. Do not use a model to pick the frozen label.

## 3. Put the files in one directory

```text
revision/E3_kit/incoming/
  writer_a.jsonl
  writer_b.jsonl
  writer_c.jsonl
```

Every conversation that was double-labelled appears in two files with the same id and the same turn text. The directory must contain at least 3 writer ids, 30 conversation ids, and 10 double-labelled conversation ids. The metadata for those minimums is `study_metadata.json`.

## 4. One ingestion command

```bash
cd .
export PYTHONPATH=.
.venv/bin/python revision/E3_kit/ingest_study.py --dir revision/E3_kit/incoming
```

This command refuses to run a model if any of these is true:

- fewer than 3 writers
- fewer than 30 conversations
- fewer than 10 double-labelled conversations
- a label that is not in the catalog
- any conversation marked synthetic

When it passes, it runs slot filling and structured output, then the executor, and writes `revision/E3_kit/incoming_results/`.

## 5. What not to run

`synthetic_dryrun/` and `smoke_conversations.jsonl` are synthetic. They are not study results. The dry-run command below does not call a model:

```bash
.venv/bin/python revision/E3_kit/ingest_study.py --dir revision/E3_kit/synthetic_dryrun --dry-run
```

It writes `SYNTHETIC_DRYRUN_NOT_RESULTS.md` only when the synthetic bundle meets the same counts. A smaller directory is refused even with `--dry-run`.
