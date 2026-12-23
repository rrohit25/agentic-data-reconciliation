# Fairness check: qwen3 slot filling at 1,500 tokens

## What was kept

The interrupted attempt that collided slot and structured onto one cache entry saved nothing under `revision/E1/`. That directory was removed before this run.

A later run, after the cache key first included the method name, had already written complete rows when this pass started: all 60 author-written questions at 3 examples (120 rows) and 50 of the 60 at 0 examples (100 rows). Both methods had `cached: false`, separate timings, and, on 19 of those 60 three-example questions, different text. Those 220 rows were kept. No partial pair was left in the file. The 1,500-token files were not rewritten (`human.jsonl` 1,803,624 bytes, `template.jsonl` 2,024,690 bytes, `cache_qwen3_30b_a3b.jsonl` 1,468,045 bytes).

The cache key is now the sha256 of `(method, schema, model, cap, shots, question_id)`. Before the remaining calls, h51, h52, and h53 at 0 examples were run as a probe. The two request hashes differed on each question, and neither reply was a cache hit:

| question | slot hash | structured hash |
|---|---|---|
| h51 | `76778f7f7f455211a1c7541bfba4f3a3e2e866369f2ebaf22083a3d7df84319c` | `c563573cbde861e716b4e2ba95dcd7b710257df7ec8b3a242877982a24d53dc5` |
| h52 | `610bcd3d1ec87fe860af2d1be675bbd1cb139adc004ef974d5cbc4fb07a43e9b` | `756c7eeb6b524b5d1be6878ad845b5485b5e139484c5809787423f8d2f9b824d` |
| h53 | `1d03797eccaac88edcb611d7e0a4f4fd3adf1e5fd955e138591fe7a138189ca4` | `c4880785d215fee7eefe2ce12ae136d0b995b6b11a2279010ef8d5aa2ca6a26f` |

Finished rows are appended one at a time. A later run of the same command skips a row that already has both methods and no error.

## Cause of the 1,500-token failures

`qwen3:30b-a3b` slot filling was not schema-constrained. With `think: false` it still wrote a reasoning essay in the answer channel and hit `max_tokens=1500` before a JSON object. That was 51/60 replies at 0 examples, 44/60 at 3 examples, and 83/140 template replies. `validate_slots` turns unparseable text into `clarify`. The corrected scorer does not count that as a clarification, so the slot arm scored near zero. Structured output was already constrained to the reconciliation schema, finished in a few seconds, and was parseable. Comparing those two settings confounds the front end with the decoder.

## What changed

Both methods were rerun as arm `cap4096_json`. Same model, `think: false`, same prompts, same few-shot selector, same corrected scorer. Both methods were decoded with Ollama `format` set to the reconciliation-spec schema (`reconciliation_spec` in `nl/structured.py`). That is the schema for both front ends: both are supposed to emit the same specification. The output cap was 4,096 for both. Results are in `revision/E1/cap4096_json/`. The 1,500-token rows were not edited.

Giving both methods the same schema does not make the calls identical. The cache key includes the method, the probe hashes differ, and 19/60 three-example replies differ in text. Temperature 0 is not bitwise stable here, so the aggregates can still move by a question or two.

## Results

Unparseable counts are replies whose raw action is `unparseable`. False clarification credit (gold clarify marked correct while the raw action was not `clarify`) is 0 in every cell below.

Author-written questions, 26 execute, 29 clarify, 5 refuse.

| arm | examples | method | exact spec | result-set match | raw clarification | raw refusal | unparseable | wrong executions that ran | overall |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| cap1500, schema on structured only | 0 | slot | 4/26 | 4/26 | 0/29 | 0/5 | 51/60 | 4/60 | 4/60 |
| cap1500, schema on structured only | 0 | structured | 17/26 | 19/26 | 13/29 | 2/5 | 0/60 | 25/60 | 32/60 |
| cap1500, schema on structured only | 3 | slot | 10/26 | 10/26 | 0/29 | 0/5 | 44/60 | 5/60 | 10/60 |
| cap1500, schema on structured only | 3 | structured | 16/26 | 17/26 | 17/29 | 3/5 | 0/60 | 20/60 | 36/60 |
| cap4096, schema on both | 0 | slot | 17/26 | 19/26 | 13/29 | 2/5 | 0/60 | 25/60 | 32/60 |
| cap4096, schema on both | 0 | structured | 17/26 | 19/26 | 13/29 | 2/5 | 0/60 | 25/60 | 32/60 |
| cap4096, schema on both | 3 | slot | 16/26 | 17/26 | 16/29 | 3/5 | 1/60 | 21/60 | 35/60 |
| cap4096, schema on both | 3 | structured | 16/26 | 17/26 | 17/29 | 3/5 | 0/60 | 20/60 | 36/60 |

Template questions, 120 execute, 15 clarify, 5 refuse, 3 examples.

| arm | method | exact spec | result-set match | raw clarification | raw refusal | unparseable | wrong executions that ran | overall |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cap1500, schema on structured only | slot | 54/120 | 54/120 | 1/15 | 1/5 | 83/140 | 1/140 | 56/140 |
| cap1500, schema on structured only | structured | 117/120 | 120/120 | 8/15 | 5/5 | 0/140 | 8/140 | 130/140 |
| cap4096, schema on both | slot | 117/120 | 120/120 | 8/15 | 5/5 | 0/140 | 8/140 | 130/140 |
| cap4096, schema on both | structured | 117/120 | 120/120 | 8/15 | 5/5 | 0/140 | 8/140 | 130/140 |

The three template result-set matches that are not exact specifications are still not counted as correct executions. One author-written slot reply at 3 examples remained unparseable even at 4,096 tokens (h15). It is not counted as a clarification.

Slot filling does not still lose once it is decoded with the same schema and a cap large enough to finish the object. At 0 examples the two methods match on every reported count. At 3 examples they differ by one clarification and one overall point on the author-written set, and they match on the template set.

## Recommendation for the paper

Do not present the 1,500-token qwen3 slot-filling collapse as evidence that slot filling is a weaker front end. Those replies died in free-form prose before any specification existed. On this model, with thinking disabled, a 4,096-token cap, and both front ends constrained to the reconciliation schema, slot filling and structured output agree (author-written overall 32/60 and 32/60 with no examples; 35/60 and 36/60 with three examples; template 130/140 and 130/140). Structured decoding is what made a parseable specification possible at the smaller cap. The claim to state is that the catalog gate and the executor score that specification, and that either front end can feed them once decoding is forced to emit it. Do not claim that structured output is more accurate than slot filling on the larger model after that constraint is matched.

## Commands

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
export PYTHONPATH=.
export LLM_NO_THINK=1
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 0 --max-tokens 4096 --arm cap4096_json --json-both --ids h51,h52,h53
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 0 --max-tokens 4096 --arm cap4096_json --json-both
.venv/bin/python run_e1.py --suite human --model qwen3:30b-a3b --shots 3 --max-tokens 4096 --arm cap4096_json --json-both
.venv/bin/python run_e1.py --suite generated --model qwen3:30b-a3b --shots 3 --max-tokens 4096 --arm cap4096_json --json-both
```

The three-example author-written rows were already complete, so the third command was not run again. A rerun skips finished pairs.
