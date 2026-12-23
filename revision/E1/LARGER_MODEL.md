# Larger-model arm

Model: `qwen3:30b-a3b` (Ollama id `ad815644918f`, 30.5B mixture-of-experts, about 3B active, Q4_K_M, 18 GB on disk, loaded at about 20 GB). This is not a dense 32B model. A `qwen2.5-coder:32b` pull needs about 20 GB free, and the data volume had about 4.4 GB free, so it was not downloaded. `qwen3:30b-a3b` was already installed and is the largest local model.

Scorer: the corrected E1 scorer. An out-of-catalog `execute` is validator-blocked and is not a clarification. Unparseable text is also not a clarification, even though `validate_slots` rewrites it to `clarify`. Primary execution is exact specification match. Result-set equality is secondary. Across every `qwen3` row, the count of gold-clarify turns marked correct while the raw action was not `clarify` is 0.

Decoding: temperature 0, seed 0, max tokens 1500, same catalog prompt and the same few-shot selector as the 7B arm. `LLM_NO_THINK=1` was set. The OpenAI-compatible route still spent the token budget on a reasoning field and returned empty or cut-off JSON. Those rows were deleted and the arm was rerun with Ollama's native `think: false`. The 7B cache `revision/E1/cache.jsonl` was not modified (227,685 bytes, dated 14 Dec 2026 16:57). This model's completions are in `revision/E1/cache_qwen3_30b_a3b.jsonl`.

## What the zero clarification rate means

On the 60 author-written questions, slot filling's raw clarification rate stays 0/29. That is not a clean decision to execute or to clarify. Most slot replies are unparseable prose that runs into the 1,500-token cap before a JSON object: 51/60 at 0 examples and 44/60 at 3 examples. The validator would have scored 26 and 25 of the gold-clarify turns as clarifications. The corrected scorer does not.

Structured output does return JSON. Its raw clarification rate rises with this model: 0/29 on `qwen2.5-coder:7b` to 13/29 (0 examples) and 17/29 (3 examples). It does not reach 29/29. The other gold-clarify turns are raw `execute` (16 and 12). Validator-blocked is 0, because the schema cannot emit an out-of-catalog destination.

## Counts

Author-written questions: 26 execute, 29 clarify, 5 refuse.

| setting | method | exact spec | result-set match | raw clarification | raw refusal | unparseable replies | wrong executions that ran | overall |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0 examples | slot | 4/26 | 4/26 | 0/29 | 0/5 | 51/60 | 4/60 | 4/60 |
| 0 examples | structured | 17/26 | 19/26 | 13/29 | 2/5 | 0/60 | 25/60 | 32/60 |
| 3 examples | slot | 10/26 | 10/26 | 0/29 | 0/5 | 44/60 | 5/60 | 10/60 |
| 3 examples | structured | 16/26 | 17/26 | 17/29 | 3/5 | 0/60 | 20/60 | 36/60 |

For comparison, `qwen2.5-coder:7b` raw clarification on the same 29 questions is 0/29 for both methods at both shot settings. Exact-spec execution there ties at 11/26 (0 examples) and 16/26 (3 examples).

Template suite, 120 execute, 15 clarify, 5 refuse, 3 examples. Slot filling is unparseable on 83/140 replies.

| method | exact spec | result-set match | raw clarification | raw refusal | wrong executions that ran | overall |
|---|---:|---:|---:|---:|---:|---:|
| slot | 54/120 | 54/120 | 1/15 | 1/5 | 1/140 | 56/140 |
| structured | 117/120 | 120/120 | 8/15 | 5/5 | 8/140 | 130/140 |

The three result-set matches that are not exact specs are the same off-by-one / empty-window issue as on the 7B arm. They are not counted as correct executions.

Pilot, 10 requests, 3 examples. Slot exact 4/6, raw clarification 0/3, overall 4/10. Structured exact 5/6, raw clarification 1/3, raw refusal 1/1, overall 7/10. `pilot_fu` is scored with the frozen gold reply for h01 in the history. An exact score on that turn is not follow-up skill.

## Commands

```bash
cd .
export PYTHONPATH=.
export LLM_NO_THINK=1
.venv/bin/python run_e1.py --suite pilot --model qwen3:30b-a3b --shots 3
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 3
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 0
.venv/bin/python run_e1.py --suite generated --model qwen3:30b-a3b --shots 3
```

The template process was interrupted at `x116` and resumed with the same command. Completed rows were skipped. The resume finished 280/280 template rows. `revision/E1/RESULTS.md` is the combined 7B and qwen3 table.
