# Outside-writer conversation kit

Send writers only `WRITER_INSTRUCTIONS.md`, `label_template.csv`, and `label_template.jsonl`. Do not send the model prompts, the few-shot pools, the existing question set, or `smoke_conversations.jsonl`.

`SAMPLE_SIZE.md` is the study plan: at least 3 writers and 30 conversations, with a second label on a shared subset and Cohen's kappa before any model run.

Check a returned file:

```bash
cd .
export PYTHONPATH=.
.venv/bin/python revision/E3_kit/validate_labels.py --questions path/to/writer.jsonl
.venv/bin/python revision/E3_kit/validate_labels.py --compare writer_a.jsonl writer_b.jsonl
```

After labels are frozen, run both methods and the executor:

```bash
.venv/bin/python revision/E3_kit/run_e3.py --questions path/to/frozen.jsonl --model qwen2.5-coder:7b --shots 3
```

The smoke file is synthetic and is not study data:

```bash
.venv/bin/python revision/E3_kit/run_e3.py --questions revision/E3_kit/smoke_conversations.jsonl --allow-synthetic --shots 0 --model qwen2.5-coder:7b
```
