# Agentic data reconciliation — artifact

This repository is the code, question sets, and recorded results behind
the IEEE Access submission on agentic data reconciliation. It does not
contain model caches, credentials, stage keys, service accounts, or the
generated SQLite and Parquet inputs. Those inputs are rebuilt with
`regenerate_datasets.py`.

## Hashes named by the paper runs

| name | sha256 in this repository |
| --- | --- |
| `code_sha256` of the eight-file walk, recorded by the 10M runs | `86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d` |
| `code_sha256` of the eight-file walk, recomputed on this tree | `b0456189d25e954cbf5ed06a762599b2887570daeb9c1219cf7321d6db2c6cc3` |
| `e8_preflight_launch.py` | `2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840` |
| `run_e1.py` | `1001a1b4ee4d47a97cbdb19ff739342ed255997e285b6e67d939187e1b0c3884` |
| `nl/structured.py` | `b52c1fbcd6b102263d411db272d33c4ced075f1f3894a0cfd7dd9fd371ab9dec` |
| `e8_copy_results.sh` | `f7d6da200a41e6c1cb841daa3ba4a009cdf5de4e4eed532ed04708821f7b5e36` |
| `spark_recon.py` alone (includes the later digest-accounting fix) | `55fb08d37f2c33504c764fc55cb60d2193f65fec5ad351efb6f42573dbd4f26d` |
| `revision/E2/e2.jsonl` | `f34041fa00f0d7949aea207f5169380c9781b254bd8eaf9e8c361656adefb550` |

`code_sha256` is the value stored in the three 10M completion files
(seeds 7, 8, and 9) and in `revision/infra/runs/E8_10M_SUMMARY.md`.
Every file named in `TABLE_SOURCES.md` matches the sha256 in that file.
The commands are in [Verify hashes](#verify-hashes).

Local absolute paths in run notes, command listings, and the `cwd`
field of `revision/E2/e2.jsonl` were replaced with `<REPO_ROOT>` or
relative paths, and the default GCP project id in
`revision/infra/e8_copy_results.sh` was replaced with
`${GCP_PROJECT_ID:?set GCP_PROJECT_ID}`. No measurement, label, or
result row was changed. Because of these replacements, `run_e1.py`,
`e8_copy_results.sh`, and `revision/E2/e2.jsonl` no longer have the
bytes they had when the runs were recorded.

Tables 23 and 24 report Spark `input_bytes`, `input_records`, and
`shuffle_read_bytes` from the three recorded 10M JSONL files.
`spark_recon.py` in this repository now charges the Parquet rows read by
`digest_compare`. That edit is for future runs; the recorded JSONL files
were not regenerated, so `code_sha256` recomputed on this tree differs
from the value recorded by those runs.

The local partition-level incremental materialized-view baseline
(Table 26) is in `revision/IVM/`: `run_ivm.py`, the recorded result
`ivm_local.jsonl`, and the summary `IVM_RESULTS.md`. The baseline class
is `IncrementalMaterializedView` in `recon/mv_baseline.py`.

## Verify hashes

From the repository root.

Launcher hash. This does not load Spark:

```
python3 revision/infra/e8_preflight_launch.py --print-sha
```

Recorded and expected: `launcher_sha256 2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840`.

`code_sha256`, by the function the runs called. `python3 spark_recon.py --phase fingerprint` prints `code_sha256` and `bundle_sha256`. That process imports the driver. The same recipe without that import is:

```
python3 - << 'PY'
import hashlib, os
from pathlib import Path
root = Path(".").resolve()
files = [root / "spark_recon.py", root / "spark_e2.py"]
for dirpath, _, names in os.walk(root / "recon"):
    for name in names:
        if name.endswith(".py"):
            files.append(Path(dirpath) / name)
files = sorted(set(files))
h = hashlib.sha256()
for path in files:
    rel = os.path.relpath(path, root).encode()
    h.update(rel + b"\0")
    h.update(path.read_bytes())
    print(hashlib.sha256(path.read_bytes()).hexdigest(), rel.decode())
print("code_sha256", h.hexdigest())
PY
```

On this tree the command prints `code_sha256 b0456189d25e954cbf5ed06a762599b2887570daeb9c1219cf7321d6db2c6cc3`. The 10M runs recorded `code_sha256 86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d`, before `spark_recon.py` was changed to charge the Parquet rows read by `digest_compare`.

Single files cited by the run notes:

```
shasum -a 256 run_e1.py nl/structured.py spark_recon.py \
  revision/infra/e8_preflight_launch.py revision/infra/e8_copy_results.sh
```

Table sources. This checks every sha256 in `TABLE_SOURCES.md` against the file in this tree:

```
python3 - << 'PY'
import hashlib, re, sys
from pathlib import Path
root = Path(".")
text = (root / "TABLE_SOURCES.md").read_text()
rows = re.findall(r"\| `([^`]+)` \| `([0-9a-f]{64})` \|", text)
bad = 0
for rel, exp in rows:
    got = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    if got != exp:
        bad += 1
        print("MISMATCH", rel)
        print(" recorded", exp)
        print(" export  ", got)
print(f"{len(rows)} files, {bad} mismatches")
sys.exit(1 if bad else 0)
PY
```

Expected: `38 files, 0 mismatches`.

## How to read a result row

E1 rows are scored by `nl/structured.py` and `run_e1.py`. The primary
execution score is exact specification equality after sorting destinations
and classes. Result-set equality is secondary. An `execute` that the
catalog validator rewrites to `clarify` is `validator_blocked` and is not
counted as a correct clarification. Unparseable text is not a clarification.

## Tables

Commands are from the repository root. `PYTHONPATH=.` is required.
Question sets are `nl/human_suite.jsonl` (60 author-written) and
`nl/request_suite.jsonl` (140 template). Gold specs are the `gold` field
on each line. Few-shot pools are `revision/E1/fewshot_pool.jsonl` and
`revision/E1/fewshot_pool_heldout.jsonl`. The frozen selection is
`revision/E1/human_fewshot_selection.json` and `revision/E1/FROZEN_EVAL.md`.

### Tables 4–17 (historical runs)

These rows were audited for the manuscript and are not recomputed by
`tools/build_tables.py`.

| table | file |
| --- | --- |
| 4–7 | `results/perf.jsonl` (planted counts, turn-1 ratios, follow-ups, latency) |
| 8–9 | `results/spark.jsonl` (single-host Spark, seed 7) |
| 10 | `results/spark_gcp.jsonl` (warm 1M and retail, seed 7) and `results/spark_gcp_large.jsonl` (10M, seed 7, sessions 0 and 1) |
| 11 | `results/h4.jsonl` (medium bound sweep) and `results/h4_large.jsonl` (large bound sweep) |
| 12 | `results/h4_robust.jsonl` (heavy tail, seeds 7, 8, and 9) |
| 13 | `results/datadiff.jsonl` |
| 14–16 | `results/h1_qwen.jsonl` (qwen2.5-coder generated suite; the other `results/h1_*.jsonl` files are the same study) |
| 17 | `results/h1_human_qwen.jsonl` (author-written suite; not the structured-output rescore) |

`results/adversarial.jsonl` backs the drift paragraph and Figure 2.
`results/scaling.jsonl` backs the Figure 5 worker sweep.

### Table 18 — 7B, same catalog, two front ends

Corrected scorer. The 7B rows are in `revision/E1/human.jsonl` and
`revision/E1/template.jsonl`. Narrative and the superseded appendix:
`revision/E1/RESULTS.md`, `revision/E1/HUMAN.md`, `revision/E1/TEMPLATE.md`.

### Table 19 — qwen3 cap 1500 and cap 4096

Cap 1,500, schema on structured output only: the `qwen3:30b-a3b` rows in
`revision/E1/human.jsonl` and `revision/E1/template.jsonl`. Cap 4,096,
schema on both front ends: `revision/E1/cap4096_json/human.jsonl`,
`revision/E1/cap4096_json/template.jsonl`, and
`revision/E1/cap4096_json/run_manifest.json`. The write-up is
`revision/E1/LARGER_MODEL_FAIRNESS.md`. The cap-1500 files were not
rewritten by the cap-4096 arm. Completion caches for both arms are omitted.

### Table 20 — materialized view

`revision/E2/e2.jsonl`, with `revision/E2/E2.md` and
`revision/E2/MV_COMPARISON.md`. All three match the sha256 in
`TABLE_SOURCES.md`.

### Table 21 — catalog faults

`revision/E4/e4.jsonl` and `revision/E4/E4.md`. The catalog snapshot is
`revision/E4/catalog_copy.json` and `revision/E4/catalog_faults.json`.

### Table 22 — reuse suite

`revision/E6_E7_results.md` and `revision/refinement_guard_fix.json`.
Unit checks: `tests/test_reuse_correctness.py`, `tests/test_refinement.py`.

```
PYTHONPATH=. python -m pytest tests/test_reuse_correctness.py tests/test_refinement.py tests/test_e1_scoring.py tests/test_e3_ingest.py
```

### Table 23 — 10M distributed, seeds 7, 8, and 9

Summary: `revision/infra/runs/E8_10M_SUMMARY.md`. The following table in
the generated TeX is the per-turn means from the same three files.

| seed | rows | completion |
| --- | --- | --- |
| 7 | `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.jsonl` | `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.completion.json` |
| 8 | `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.jsonl` | `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.completion.json` |
| 9 | `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.jsonl` | `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.completion.json` |

Launcher scripts are under `revision/infra/`. They use the placeholder
`YOUR_GCP_PROJECT_ID`, and `e8_copy_results.sh` reads the project from
`E8_PROJECT` or `GCP_PROJECT_ID`. None of them contains a key.

The scripts named `e8_*_draft.sh` are the launch, run, deploy, pipeline,
and teardown scripts for the distributed run. The launch and teardown
tests call them by these names.

Rebuild Tables 18–23, and the per-turn means that follow Table 23, from
these files:

```
python tools/build_tables.py
```

That writes `generated/revision_tables.tex` and `TABLE_SOURCES.md`.

### E3 writer kit

`revision/E3_kit/` holds the writer instructions, the label template, the
ingest gate, and the synthetic dry run in `revision/E3_kit/synthetic_dryrun/`.
A dry run of the ingest gate writes `SYNTHETIC_DRYRUN_NOT_RESULTS` marker
files, which are not results and are not kept in this repository.
The ingest command refuses a run with fewer than 3 writers, 30
conversations, or 10 double-labelled conversations. Caches from the smoke
call and from the study run are omitted.

The outside-writer study files are:

- `revision/E3_kit/writer_files/original/` — the returned writer files, with the clarify and refuse reasons in the reason column
- `revision/E3_kit/writer_files/incoming/` and `revision/E3_kit/incoming/` — the study copy, with namespaced conversation ids
- `revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl`
- `revision/E3_kit/incoming_results/E3_RESULTS.md`

The study has four outside writers, 51 conversations, and 10 double-labelled conversations.

## What was left out

- `nl/recon.sqlite` (about 282 MB) and every Parquet or Kafka input. Rebuild them with `regenerate_datasets.py`. A rebuilt store is a new sample; the jsonl files are the measurements.
- Model completion caches (`revision/E1/cache*.jsonl`, `revision/E1/cap4096_json/cache*.jsonl`, `results/llm_cache_*.jsonl`, `revision/E3_kit/cache_*.jsonl`).
- Run directories that hold a stage key (`revision/infra/runs/*/e8_ssh_keys` and `e8_stage_ed25519`). Only the three seed result files and `E8_10M_SUMMARY.md` were copied from those runs.
- `.venv`, `.venv311`, `__pycache__`, and `data/`.
- `results/spark_large_proposed_partial.jsonl`, a partial file, not a table source.
- Nothing from any other repository.

`revision/infra/e8_gcloud_shim.sh` prints the public-key line `ssh-ed25519 AAAAC3…FakeStageKeyForDryRun` when a dry run asks for a public key. That string is a stub. It is not a private key, and no stage-key file is in this tree.

`e8_copy_results.sh` contains no GCP project id. The word oracle remains in `run_e1.py` and `revision/E6_E7_results.md`, where it means the gold result of a comparison. It is not an organization name.

Internal working notes, runbooks, and recruitment text are not part of this repository. The code is released under the MIT License; see `LICENSE`.

## File hashes in this export

| path | bytes | sha256 |
| --- | ---: | --- |
| `.gitignore` | 164 | `de317a8fa831e9feb89c63aee5e53f62c40b581743330bf832c8ce07f0330279` |
| `LICENSE` | 1093 | `4e876fe94eb5d8d08d7b4b2edda60801798084badfd29f78c1cd92b48de86f18` |
| `TABLE_SOURCES.md` | 6220 | `25eb1c7c31d4dbbf5bc15412bef1220b13e2ba35b0bc5bc3a2a8779aa1b80635` |
| `generated/e1_qwen_table.tex` | 2261 | `999dda07627545e6b6805dca852e5e8ca28f9c500b1f6c9a7b3c95725b8be497` |
| `generated/e1_table.tex` | 1223 | `0a7353d03d5a0210510a8a95fda29b9efba27483c4bfdd3c71e7864ff6872e79` |
| `generated/e2_table.tex` | 1672 | `36aa6f1e85728ca6e0c3158bed1cae610ddd30b480637d456d28c62f7cc3fa21` |
| `generated/e4_table.tex` | 664 | `4144487e36b256fcbb6a7aa4893b49ea83cad92dc0880c035a47510d977ab0c5` |
| `generated/e6_table.tex` | 897 | `63d383ada4e489621283962f86b26af9e6493dd6f0de59e01d4623f3fc889504` |
| `generated/e8_tables.tex` | 2235 | `a3afe387e0e2a1edb87b4abf7867d99a928b11cb56c7e1a9a759526591e10d59` |
| `generated/revision_tables.tex` | 8669 | `a0ab023528cc86322c1a00136378a2f51437eee4520ba0de0628a299a667e0f5` |
| `make_report.py` | 41014 | `9e1dc28179d0c8c9f6d25d7a27d82aa91c356ae0efc265313cb61a7d8cde5c40` |
| `nl/human_suite.jsonl` | 18826 | `aa6d8145de2f56d3eb641fe4f1eb7d69b41eeff9b14af38e99affe84ae065635` |
| `nl/human_suite.py` | 13644 | `41bbd527fda9b2f1f4b19df50932b503580fa9133163fafcfed7ee5377f26172` |
| `nl/request_suite.jsonl` | 44759 | `d35a10c44b8e3a611f7c311ea1ce8e6ed3a1919ac24c3800e1f27795a32f3c5a` |
| `nl/structured.py` | 11308 | `b52c1fbcd6b102263d411db272d33c4ced075f1f3894a0cfd7dd9fd371ab9dec` |
| `nl/suite.py` | 11252 | `e668a3434c782af530f9124f01cc6172cf20c0a62770955225fc3e7ad29fcebb` |
| `recon/engine.py` | 11098 | `221d2a15c854db4a9c90fdc9ef579b2c5213f879b8a932c0978df0cf6c654457` |
| `recon/external.py` | 2882 | `f037a7efc242cc95c85edf676d6297e748eedf736f72e7b212f851a7fa9188a4` |
| `recon/gen.py` | 12857 | `0398c078a817cd38fc4f29a85883d65713b0b14fd8658d7940bbec970320b3b8` |
| `recon/mv_baseline.py` | 10269 | `edb95bba91b35aa50bdfd941ef56cddf175b497be887da1381e9d5f861e1857f` |
| `recon/scoring.py` | 4277 | `c3c99e77654ea4703ae50743ef3a8e8ea7065143325a840db11ee76e7c4c0e38` |
| `recon/systems.py` | 17943 | `6333ab0c272653d3cbc125cf53f25a55c74addf47e38f2053869e94132f67b59` |
| `regenerate_datasets.py` | 1202 | `0b83cf13f400ff4bddc155dfd1d9820183e7803b9f94b68351a94e01199be287` |
| `results/adversarial.jsonl` | 443292 | `922c4790f86ca5c63378a094cec03c7b89ecfade07536b01e9c3144ea7a11b06` |
| `results/datadiff.jsonl` | 57347 | `4c4677fa2d3207004e1888745fbc7e76f357c192f86480e7fecdee6e3c67afd0` |
| `results/h1_dscoder.jsonl` | 599939 | `41f76de566d5bd6ac7bbdc2f30afdbf471c30a399c465faa1f3eb78eeecf8a41` |
| `results/h1_gemma.jsonl` | 542980 | `ad3487e203dd13ee6cdc3c2539e054c48988c4bd37c5c483f571f25f17d84175` |
| `results/h1_human_dscoder.jsonl` | 209831 | `290640b26ff623885ff1718213f03aef256d9fc0ad3f74020f173e44b7d075bf` |
| `results/h1_human_gemma.jsonl` | 172555 | `c9f26a97e9c411cdbd30c529308f047b148818cde844e2f11955775f4564e2aa` |
| `results/h1_human_llama.jsonl` | 191386 | `920d7fbd4e71993eb0d6b75d1f9e85fd0c63cba0e0f8e4c6ee233da9d74fe652` |
| `results/h1_human_qwen.jsonl` | 191511 | `cc81680699d7418839a1d8b56052d6af31ed072632dab9ae7c54c46421b02078` |
| `results/h1_human_qwen3.jsonl` | 60738 | `36c25fd76c7b95fc2a657723f059870d1cb79020b3ca01b5cc8cbf39ad3f925c` |
| `results/h1_llama.jsonl` | 585476 | `67cd78c9e09d557ef857fcc6b7989e81c976e512b5c746f462366e7823415fc1` |
| `results/h1_qwen.jsonl` | 534727 | `13ad89deb1f825b8c2f01a94dc1aaa6b23fc7986313c5699c4a0443fdc5c82f0` |
| `results/h1_qwen3.jsonl` | 163106 | `1231592037b4d6590a89bd5b3aa43508d0da99dde7d07058e7c9e7c6704d81b6` |
| `results/h4.jsonl` | 37638 | `0879386d8f44ae7eb7b16be3fad280250a2b7a1be322b663a6511c3de0ecab89` |
| `results/h4_large.jsonl` | 38167 | `8f3513de765aa780d52fc78769d8f82b15f2a2179e3b49457e18612ea28f3212` |
| `results/h4_robust.jsonl` | 57704 | `f56116b55d17dee482246688ea63d57bcbed7bd6a1b5207aae847e0e5776a1e3` |
| `results/h4_robust_large.jsonl` | 20083 | `8678653f7d503bd67d81ad336f744506f673f0b7aed8a7a19f6bc6c5d851bbc3` |
| `results/perf.jsonl` | 4186434 | `eb4a40c1f44bcb8c503fb4fd5b863025be721a48114d42893add4dc3a849504c` |
| `results/scaling.jsonl` | 525578 | `9803972945cf13366200fcc3d95648592a1174dad651275b174998980254b8d6` |
| `results/spark.jsonl` | 97769 | `a1b128b498c58ba5e04ccc505f61dab56e419c92ca14381658b1ded48aae2e9d` |
| `results/spark_executors.jsonl` | 49472 | `560e014aafd42e955ab201582a40bdcada7bf7fb8885cbf7f9fa0d4b62b7c203` |
| `results/spark_gcp.jsonl` | 84051 | `a480f5d49f14e8e7bedb5e5b3bc10c1d0f5dfe6141aac08ed1c1df0c8b9b40fc` |
| `results/spark_gcp_large.jsonl` | 19095 | `5c50cd6a59d8e2264e8ab56714a590ccefcf665ad613b535b3b23802755068c3` |
| `revision/E1/FROZEN_EVAL.md` | 46684 | `7e1efdb7c8ffdb83bbc9a7007a26c92eb7ce8bb3b1ebe4b8176cd2239ad7c9ad` |
| `revision/E1/HUMAN.md` | 21599 | `4fa57a48ef4505c636cf4ad5644d7a62b54fa990c209f476b2e585c0fcca26c2` |
| `revision/E1/LARGER_MODEL.md` | 4276 | `2d52befc9e991ac95f35592a111096cb90d6f253b9f7148bee9cb572ec410d19` |
| `revision/E1/LARGER_MODEL_FAIRNESS.md` | 7168 | `9012e420c9819e01a1bb71f95e84997eb750258803c42602169553c2796fdd12` |
| `revision/E1/PILOT.md` | 56413 | `f81919fc378c44cff22a552582bdcc34ea51e4e57727f6d67a9ad0f24a92e443` |
| `revision/E1/RESULTS.md` | 19349 | `ed187add481e552ecdd609a9adb7df5557dc650385a331bfd2028f95eede8006` |
| `revision/E1/TEMPLATE.md` | 11702 | `de2d5c9180a9a95e1e396c62428dd27ad46163c68b586d48a0b9a00e94fec00b` |
| `revision/E1/cap4096_json/human.jsonl` | 611910 | `dab92feb2c07dfea2ca199cbafebef65a0caba60ee36cb01e8a989012f5733b5` |
| `revision/E1/cap4096_json/run_manifest.json` | 724 | `c1ad99a6a1b1cf0fa82fdd6eb82a2aadf3cda0ac76605057122006033741ad4c` |
| `revision/E1/cap4096_json/template.jsonl` | 707145 | `7ed11eea39ecb7f201120a6b5f0eea4e332a684c91f1546b65d7ed3e65e83a7c` |
| `revision/E1/fewshot_pool.jsonl` | 21932 | `76a4f66e2a93b84291f4f1097bab073f145e22fc3dadb6e0710ac10e064fb730` |
| `revision/E1/fewshot_pool_heldout.jsonl` | 22185 | `5a3ae84e75c318c730fc1d67fcf0ecde3652a0dec316b0abbd62a3b770dc8e7f` |
| `revision/E1/human.jsonl` | 1803624 | `01f6829489148afde44b2e4252f4d54f6808a8249095b217f6de1fc4a3e1f702` |
| `revision/E1/human_fewshot_selection.json` | 89520 | `d8a38c4b7e3d20967601c9d65d2f8b33836d2a1c5e125342e2aa70bff7ca9ab0` |
| `revision/E1/pilot.jsonl` | 136876 | `bc6978dee59bbd20ef347992ed8c88d9f8198a7b18adc2f32936c4ffc3e9dbd1` |
| `revision/E1/template.jsonl` | 2024690 | `cdecfe89509080a5236b24ba3f3d0fb4f43b79ee2ae06430b67ded10c067485a` |
| `revision/E2/E2.md` | 46954 | `e16513277707deeafe9d100973cc670ad3311816916235df8b814bb30c618656` |
| `revision/E2/MV_COMPARISON.md` | 7622 | `a67c5d91e4185cc63c2e309d021312d5101f5f59fbfaab5187d43a2a4b930c88` |
| `revision/E2/e2.jsonl` | 463088 | `f34041fa00f0d7949aea207f5169380c9781b254bd8eaf9e8c361656adefb550` |
| `revision/E3_kit/KAPPA_PROTOCOL.md` | 2778 | `e0bac66fc6066a52bd317e70943e897e4cfaeaee58f4ae704e1a4eddef488f1b` |
| `revision/E3_kit/README.md` | 1035 | `f253c0c8b299d31dc05cb99fddf7c7aa1ba9ae582a76a0d7fbd0b3b6fcf7b89b` |
| `revision/E3_kit/SAMPLE_SIZE.md` | 3212 | `bf2cef6ec58b9c2e17d52fc2ee71fe79db3925249d5b1cee3882acff05c0abde` |
| `revision/E3_kit/WRITER_INSTRUCTIONS.md` | 5769 | `3fb4f8b466598d401def236e634df76cbffdb4a66bedc343857272b4d91b2a36` |
| `revision/E3_kit/e3_qwen2_5_coder_7b.jsonl` | 10412 | `855dc0631fe98f2c29d9a21663b50d1955aa39378d52c1b27a22461a619897c6` |
| `revision/E3_kit/e3_qwen2_5_coder_7b.md` | 2274 | `5faf61bb66f9ba9d8b2a83eb4dfcecaed919b77925f24fa8a332939b05c8b8be` |
| `revision/E3_kit/incoming/W01.jsonl` | 10502 | `31f590a781e0a36d7ad5e44bc016d6a320f094fbbc77197ed8b9eb5a8314e65b` |
| `revision/E3_kit/incoming/w1.jsonl` | 16512 | `6698814eb39e56e2c13f61476d57ad7405ac6ff69834e825624c487c8c163b69` |
| `revision/E3_kit/incoming/w2.jsonl` | 3800 | `8ec2e66d8e17d848984b2ef55f6b175c2bacc7f249336a5ecf36d46a0cf4ebb5` |
| `revision/E3_kit/incoming/w3.jsonl` | 4149 | `a9afde4d79c56a8508f473cc20fd022256b7ff1db2d0e2608acba26c8fb10ea0` |
| `revision/E3_kit/incoming/w4.jsonl` | 7246 | `6b7b5676e43b0707d590400acab75080f2bb4656db46aef3fb8a45119aae2a89` |
| `revision/E3_kit/incoming_results/E3_RESULTS.md` | 6294 | `c7e7424fa0d3773616da59db4289a79e2a1bdf72fd7ffd83073f4e00eccea2c8` |
| `revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl` | 228095 | `2af2f00fc06ae652316bf9b83678eb49e3f1de48b778a8768b1d353cdcad47fc` |
| `revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.md` | 23288 | `13eee15857b8559e03d176fa4f55b75799b3f38295b95302984465be78fadd93` |
| `revision/E3_kit/ingest_study.py` | 7885 | `afcc365aadf053ea3ea77ebd6c6b1810b76eb0d6fe022a3cd7e5f2ba08700c1d` |
| `revision/E3_kit/label_template.csv` | 104 | `d5612c706a3cd66d604c60a0bde657767bd6d740bc0983c39b2e39390ea32313` |
| `revision/E3_kit/label_template.jsonl` | 404 | `7826ab7f50e10a69cb9fe15cba49ef585f0024e99ff8147f86d6916a1f11d1f6` |
| `revision/E3_kit/run_e3.py` | 10424 | `ad7e41a312bfb700e06453d9cdaa18737dbf6d0ede0a4e8b0c01e7d121939c1c` |
| `revision/E3_kit/smoke_conversations.jsonl` | 1835 | `dfb960c19094090caaed5003139317609e4bd67c020c73844e1a8a0eac7ea123` |
| `revision/E3_kit/study_metadata.json` | 996 | `216379b711170c6e014f6c80b18399ea7e6d9a4e7c58eaf8dba64ebc7055e88b` |
| `revision/E3_kit/synthetic_dryrun/writer_a.jsonl` | 14660 | `98354c16bbdbb4f897b5d4a744dd5e427ce745b8af8394d02b4d3c0ed3b57370` |
| `revision/E3_kit/synthetic_dryrun/writer_b.jsonl` | 4863 | `977a1ed9ad9a292248a32bdd7e41dfb436a148fb90e6ee3f313935dabb215a32` |
| `revision/E3_kit/synthetic_dryrun/writer_c.jsonl` | 2466 | `2282a7cab8946b8338c3b072a83507a3473425623cf6b78856900e968e58fc92` |
| `revision/E3_kit/validate_labels.py` | 12416 | `b59a93e47faf4cc9ae89df523a0bc45a0fcf67b632fee5d24fbbd2b2c05f5604` |
| `revision/E3_kit/writer_files/incoming/W01.csv` | 5351 | `3aad7b432fedef2ce5f146ad15f2aa16fbbcc3936307efcfe0d45f114f9189aa` |
| `revision/E3_kit/writer_files/incoming/w1.csv` | 8476 | `da5af9232ef42b8fee078e54573b40e890d9afe8d86bac177546948397d0de39` |
| `revision/E3_kit/writer_files/incoming/w2.csv` | 2104 | `f9284655eab8cf66d03f39facb18c063b98dd504d0ca67b46fe92b85bbaf591c` |
| `revision/E3_kit/writer_files/incoming/w3.csv` | 2222 | `939ffa02e7a1e582895b2abc3b307a337f79043d76ef9114b2a5291bf6912e79` |
| `revision/E3_kit/writer_files/incoming/w4.csv` | 3733 | `b69ce2f966cc8eff394ffdc9d0db25e67f0fb622cf8db933bc55922ec9e5ff61` |
| `revision/E3_kit/writer_files/original/W01.csv` | 5191 | `7884888bd839025b75a2e3460208c3005e9da4c34126c882d5499ae8b6d635ef` |
| `revision/E3_kit/writer_files/original/w1.csv` | 8222 | `9ea965a012fdcf45613b88e3d3f52973de791501e71ed25d78c16b374ef4762f` |
| `revision/E3_kit/writer_files/original/w2.csv` | 2062 | `528333741e1d9362b76bf796708f61395c141c9b36853dc825314a9c4f50527d` |
| `revision/E3_kit/writer_files/original/w3.csv` | 2171 | `9673e9bd3b53354aae3d63cb91afddcfc789ea19b0bd93e7eeea55d448ce7ab7` |
| `revision/E3_kit/writer_files/original/w4.csv` | 3733 | `b69ce2f966cc8eff394ffdc9d0db25e67f0fb622cf8db933bc55922ec9e5ff61` |
| `revision/E4/E4.md` | 4221 | `671306291764d83a8505a247b354cbb01650f70b4d10f58b77c548246e9362e9` |
| `revision/E4/catalog_copy.json` | 2751 | `47b124d34c078c042e37125c64d214314db5174d3bc4624e3216a66c8a5fa121` |
| `revision/E4/catalog_faults.json` | 11921 | `e9bce3ba48e0eb685a462194cfd21ee1cd1870ed8d05a513e67a1cec4b62a8cc` |
| `revision/E4/e4.jsonl` | 4631 | `51650f87766e3f27477b31c2aebc225098aa158b974e94510eccb2392631d285` |
| `revision/E6_E7_results.md` | 16755 | `9c644a81a8c1e404a4f3d1b419e034e3c50a40987a4034e0b99b67b3c5d955b7` |
| `revision/IVM/IVM_RESULTS.md` | 2320 | `3626fc030d3a9f9d5dd4de0262cd563257430cb42ee9ac6cedb45eab0808d6bf` |
| `revision/IVM/ivm_local.jsonl` | 31608 | `0c757e5d6fef6e018c91ac18bf4f5eb39b80ff720b45d48aff44e132daf6015c` |
| `revision/IVM/run_ivm.py` | 6767 | `304253498bcec240992f63176223584ef6e8ac74df140a7c80059ec42c61b770` |
| `revision/infra/E8_INFRA_SPEC.md` | 30134 | `159d11ae143e7218dcbb851b249577462769dad268925a3bc9d45e28517560c9` |
| `revision/infra/e8_bundle_gate.sh` | 2163 | `89204aa6ae74fb6e9636ee8481c06ba5247694bd1d58d087253c004b86a8fc8f` |
| `revision/infra/e8_cli_check.sh` | 3110 | `32ef2faccf71a7fb1d7b3ff138c8f9f6311d7bf9aa619c2ab8faea1d7864f79b` |
| `revision/infra/e8_copy_results.sh` | 4694 | `f7d6da200a41e6c1cb841daa3ba4a009cdf5de4e4eed532ed04708821f7b5e36` |
| `revision/infra/e8_deploy_draft.sh` | 3389 | `c13ec71e151cf576ba80ddcfa40be30197e43833b7c0838bfb947de1bc39121b` |
| `revision/infra/e8_down_draft.sh` | 8209 | `c39d8f36c1de15907f2e8f010485a8ed74c1ee62ab252f0e24ac4e7233b5d78f` |
| `revision/infra/e8_drop_caches.sh` | 972 | `59f05f7c9ef9b97ede8bb49ca21def52fba561251f80ff47b20c44385e0da935` |
| `revision/infra/e8_gcloud_shim.sh` | 6108 | `293508d64e098bc557bd4adedc4f00434c7385a968dbd1ca6c5441eeb28f87c9` |
| `revision/infra/e8_make_bundle.py` | 1756 | `1b204fe5907adcc83f3e25808a27f2b5d335b04db187e4089ae6da5e4489573e` |
| `revision/infra/e8_make_bundle.sh` | 599 | `b9492ee7e970d04d3067037e5a2691ce7c5364afd052a3b3332cc9089bb5bf8d` |
| `revision/infra/e8_mount_data.sh` | 3666 | `88d3cda3be1b3fdd36be0292d544bbc66af9a147f1a1a752f88f87c14b5c94bc` |
| `revision/infra/e8_mount_logic_test.sh` | 4790 | `4b8076cd54ef1485578be7d7848db481a12b565457fc17101af11777e870fc0a` |
| `revision/infra/e8_pipeline_draft.sh` | 5697 | `bfb9a8eb41935b5da0e035a7dff0b8a4c6614976c9add26e1288fc2189ad85ef` |
| `revision/infra/e8_pipeline_launch.sh` | 665 | `3c79016af565284d2ff29d87f4163c5a904e843c619aeb0db101b8d13ba784f3` |
| `revision/infra/e8_poll_status.sh` | 865 | `7b103b996e422ba8fdc96885581e3bca3fe0cd0dac8db047153e644039b632a1` |
| `revision/infra/e8_preflight_launch.py` | 4154 | `2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840` |
| `revision/infra/e8_preflight_launch_test.sh` | 2731 | `d289755bee13cceb5bf1dd4dec88eb8d9a86b59b8c3bc4b3868dbc263850146e` |
| `revision/infra/e8_remote.sh` | 11896 | `d28b7554fe6097f530766ea363d7a71def92f347a9f6468416954f43d57bf0a5` |
| `revision/infra/e8_remote_wrapper.sh` | 2052 | `8d1d597f7a62d0fb7b75bf673ca6cd3f459ff3c1850e13eea323d04e23ef9aef` |
| `revision/infra/e8_require_pilot.py` | 6540 | `fa33c058d4f38ce49291d81f512a8ffb06c18a971e347bc61474b505b051e7ea` |
| `revision/infra/e8_require_pilot_test.py` | 5814 | `d57caf61c3126ebb35ccf5af84cf9a14ac22056692ea935f7b37b551b5ef5e58` |
| `revision/infra/e8_require_spark_env.sh` | 2117 | `b85262b393bf246b3b3bd992ded21db72af44b7469df8ea1b131c89240d69cc5` |
| `revision/infra/e8_require_spark_env_test.sh` | 3252 | `6bf7c3fc279817144a3d0299cbfb9f319404f4f8623b7cab68a81666f12c5987` |
| `revision/infra/e8_residue_gate.sh` | 740 | `7fe2492ca53475cbf21ffcc30a71e30c86b9c129f0c8fd260e0a30ac79df809e` |
| `revision/infra/e8_run_draft.sh` | 15660 | `25190f3cfbbde2be48faf4356ceea95d1572399f99ede620787e82da4ec1ea8c` |
| `revision/infra/e8_spark_master_test.py` | 598 | `88dca92ce4f82d221f595696cc551b240f061026134003585eed5e667e93f458` |
| `revision/infra/e8_ssh_integration.sh` | 5011 | `5e1c9b4725b2bcb0ae6956d2c7c9271f02d7caf6dead7ea1eeb373a0ae6b33d6` |
| `revision/infra/e8_stage_lib.sh` | 1107 | `23c2422ee54d65f87171492eba75702b1da9c023fee144d54b97963dd7aad595` |
| `revision/infra/e8_stage_push.sh` | 1277 | `f6cac60772e80f1bb7dc84c15fff5086f26a4b5397ab2d153e14588ce0d8c32d` |
| `revision/infra/e8_stage_status_test.sh` | 1562 | `7125b89cba085f2ec62bc1b51233487de9cb4e9a36da086a9e3a8714cd8fe9b4` |
| `revision/infra/e8_status_tests.sh` | 1703 | `ec25225c0f693d479abc5c687ab470e7a0b8b26963b8545e46673e37988cd14b` |
| `revision/infra/e8_teardown_ownership_test.sh` | 2479 | `00da21ab3cacc9b5948bdbcd41c06b4753b0875982da4bdc959ba11ac756db77` |
| `revision/infra/e8_up_draft.sh` | 7445 | `4fba85cc45c42dbff99c1a4444fea5991103790e6d9935c7e776a14f5adfc0bc` |
| `revision/infra/recon_fingerprint.py` | 1403 | `85bbe76b1e81952fb7316af745912aa44c79365a7cef0d6abf0a29c6a468b85c` |
| `revision/infra/runs/E8_10M_SUMMARY.md` | 18438 | `5cfa4b8dd98343f105b428c46d47200a0a36efaab9188603c7d160a703d3fb9f` |
| `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.completion.json` | 1993 | `19583fe291e2c32073811d901f531d3b796f4878dde28c2fe09c6daed98fde22` |
| `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.jsonl` | 65595 | `aa55451f07a133ee096edc3e6e5afb56e5d5a3d5a1a079e20ddc438ffc623c95` |
| `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.completion.json` | 1993 | `57dd3ba09a5bfcb7dbb6e9f8b8d3f8d71b72fd6ce2a30d75b26be05edcb8e8e6` |
| `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.jsonl` | 65644 | `ca1056efcc408aff9cd4e495c707a9599a55e2f01ab1755759e2d880db1694a4` |
| `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.completion.json` | 1993 | `8465c759f4e0ebb57593644cf47eaded24c6a3285de6b2152cae63e51dcb10f5` |
| `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.jsonl` | 65552 | `1b3209fa91bc7338a6ebe12e3e87bd6f725a3c28613fca4e07ef01cf6d7b8cf3` |
| `revision/refinement_guard_fix.json` | 406 | `24ce2922aeec0b83370f7eaaaa94247284cb85c310492722c87f8c9510ca1741` |
| `run_adversarial.py` | 4423 | `1d26f9bbfcfe7603c240bd7355078f0b8fb5e4b4f845364b28d8e66a193fef11` |
| `run_datadiff.py` | 6962 | `02dbc28f30a90a9c06df03d0bc1b964c45801eb69216bd7c2d6360b2ff8f9392` |
| `run_e1.py` | 68893 | `1001a1b4ee4d47a97cbdb19ff739342ed255997e285b6e67d939187e1b0c3884` |
| `run_e2.py` | 28020 | `389e6ec5668c8a0af14530db27bd96861cb872a4feebf9dba082de301b0dbb87` |
| `run_e3.py` | 240 | `428f576668926faf0f99d4ce2f3def34c2a17840066d25da613092fb275e3504` |
| `run_e4.py` | 18434 | `4854226835e5b729dd3e9fc65e3fefea9ad67b9fab336b76373a173a6c7ed8de` |
| `run_h1.py` | 24257 | `33cef573caa845be529a7584bd2abac755070ee0109ba2ea4b53da475ea39012` |
| `run_h4.py` | 2141 | `6bdd3d77a7b96b9ccd14f899794cdaf166c7e0023b6cdfdd5a7a4ef608206e78` |
| `run_h4_robust.py` | 4955 | `65712aade94db6c4192199554decd2fed086347e338b6f9f55e520fa526422d7` |
| `run_perf.py` | 7312 | `8ffe85a3e4e496181815ee50767180aff0d8a357cfafc10ebd435585ad02868b` |
| `spark_e2.py` | 8192 | `ab6aefd616b565a48c407b154aff74c564e20c51b19f6d82f7f2a79e8a5c83d2` |
| `spark_recon.py` | 76894 | `55fb08d37f2c33504c764fc55cb60d2193f65fec5ad351efb6f42573dbd4f26d` |
| `tests/conftest.py` | 359 | `8cff19cf985f661e8c834cab05227a917cacdbcdca7a227554496be99d7dbc44` |
| `tests/fixtures/__init__.py` | 45 | `d13782098112226e6240eb1d8253070ea89aa3ff867e6182f17da2161e777fe4` |
| `tests/fixtures/world.py` | 5169 | `4bc97ab8a264f27aa0c4bfa6fbadd269fd05bd1aa277724da6ad0b58ff50ac8e` |
| `tests/test_e1_scoring.py` | 6821 | `8ba02da8daa49b94d77cd901cdd67ebc0a68d5c1fac74cc3e31e2ad1cb67978e` |
| `tests/test_e3_ingest.py` | 4070 | `153160291ae8ad3739207c74e4d441bc08cbf54fc34cffe15896e4c7b879d207` |
| `tests/test_refinement.py` | 5847 | `d861dedff10d38224f5dc81b11e4f18ad288e4e274b0e48416032158c5ed38a9` |
| `tests/test_reuse_correctness.py` | 15515 | `722e4a98155231982383a6ceb8a23c66d83b20d9e7cee552c0a12a99b86d8bc1` |
| `tests/test_spark_cross_partition.py` | 9242 | `24f8b0feb1016e6d0617b2ed9e57e7fefa968211e066a7272e16010558c6d2f4` |
| `tools/build_tables.py` | 28958 | `e06057390fe0d352b0e2dac905d4a3dcc506e392326b4d2b6a244c493afb31b8` |
