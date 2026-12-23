# Code freeze after R7

This note is an inventory of the current `spark_recon.py`, not a unified diff against the `453cb847` bytes. Those bytes are not in this tree. The evidence that the measured residues did not move is the comparison of `revision/infra/runs/e8_1m_r7/` with `revision/infra/runs/e8_1m_final/`: the same 42 keys match on `system`, `session`, `turn`, `agree_fresh`, `n`, `workload`, `strategy`, `rows_scanned`, `bytes`, `n_result`, `n_fresh`, and `cls_f1`, with 0 field diffs. `e8_1m_final` is the `453cb847` run. `e8_1m_r7` is this hash.

The baseline snapshot `/Users/rohit/Desktop/reconciliation-experiments_baseline_2026-12-14` does not contain the `453cb847` bytes. It has no `spark_e2.py`, so the eight-file walk cannot be computed there. Its `spark_recon.py` is 25,771 bytes, sha256 `0377190fafb8a74d3b3cb76fa4b172708c7b0181ba4ae2bd3c21497257b6e8e6`. The current `spark_recon.py` is 73,339 bytes. That snapshot is the submitted tree. There is no `diff -u` to add.

This file replaces the earlier note that said `spark_recon.py` was unedited and that `code_sha256` was still `453cb847…`. That note was wrong. `spark_recon.py` has been edited. The other seven files in the hash walk were not.

Hashes after the session-0 Kafka guard, measured by `spark_recon.py --phase fingerprint` and `e8_preflight_launch.py --print-sha`. The launcher file was not edited, so its hash is unchanged. The previous freeze was `code_sha256` `32604b51dd8528a966203e682de8c8da91956a9934f23fa94d749a22ab85f12e` and `bundle_sha256` `047f004eb6dcf7ed61cdabdfcc30accf11270802ee2381a0b9186f30f5707ac5`.

- `code_sha256` `86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d`
- `bundle_sha256` `ad6269247926e0044c2e65e9f344dbf2ad895ec14c32f5091b4099cc6d96ebdb`
- `launcher_sha256` `2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840`

## Session-0 Kafka guard (this edit)

`/Users/rohit/Desktop/reconciliation-experiments` has no `.git` directory. `git -C` that path reports that it is not a repository, so there is no commit to name. The submitted snapshot `/Users/rohit/Desktop/reconciliation-experiments_baseline_2026-12-14/spark_recon.py` is sha256 `0377190fafb8a74d3b3cb76fa4b172708c7b0181ba4ae2bd3c21497257b6e8e6`. Its session loop (lines 416–453) records offsets for every session and consumes them only inside `if k > 0`. Session 0 never subscripts an offset map. That bug is not in the submitted file. It exists only in this working tree, in the later split that stores `kafka_offsets` during generate (skipping session 0 with `if k == 0: continue`) and then, on run, assigned the no-offset function and still called `kafka_changed(off["topics"], ...)`. `def kafka_changed` does not appear in the baseline or in `/Users/rohit/Desktop/IEEE-Access-review-supplement/spark_recon.py`.

Every changed line in `spark_recon.py`:

`end_offsets`, lines 102–124, now refuses a missing topic list, a topic with no partitions, and a missing end offset. The old lines 102–109 were:

```
def end_offsets(topics):
    c = KafkaConsumer(bootstrap_servers=BOOTSTRAP)
    out = {}
    for t in topics:
        parts = [TopicPartition(t, p) for p in c.partitions_for_topic(t)]
        out[t] = {str(tp.partition): off for tp, off in c.end_offsets(parts).items()}
    c.close()
    return out
```

`kafka_changed`, lines 1054–1108, refuses a non-dict `topics`, `start`, or `end`, and reads each partition with `.get` so a missing or `None` map is not subscripted. The consume call is inside `else` at the run site, not here. The old body subscripted `end[t][p]` and `start[tp.topic][str(tp.partition)]` with no `None` check. The new function prints `KAFKA_CONSUME records=... topics=...` the first time that closure reads the broker.

The run-site branch, lines 1445–1469, replaces the old lines that were:

```
off = manifest.get("kafka_offsets", {}).get(str(int(T)))
if k == 0:
    changed = lambda: {"_records": 0, **{nm: set() for nm in names}}
elif not off:
    raise SystemExit("kafka CDC requested but manifest has no offsets for this snapshot")
changed = kafka_changed(off["topics"], off["start"], off["end"])
```

The new lines are:

```
offsets = manifest.get("kafka_offsets")
if offsets is None:
    offsets = {}
if not isinstance(offsets, dict):
    raise SystemExit("kafka CDC offsets are missing")
off = offsets.get(str(int(T)))
if k == 0:
    print(f"KAFKA_OFFSETS session={k} T={int(T)} path=no_offsets", flush=True)
    changed = lambda names=tuple(names): {"_records": 0, **{nm: set() for nm in names}}
elif (
    not isinstance(off, dict)
    or off.get("topics") is None
    or off.get("start") is None
    or off.get("end") is None
):
    raise SystemExit("kafka CDC requested but manifest has no offsets for this snapshot")
else:
    print(f"KAFKA_OFFSETS session={k} T={int(T)} path=consume", flush=True)
    changed = kafka_changed(off["topics"], off["start"], off["end"])
```

No other file in the eight-file hash walk changed. `e8_preflight_launch.py` did not change.

The seed-7 medium run for this hash is `revision/infra/runs/e8_1m_kafka_local/`. It used a real Homebrew Kafka 4.4.0 broker on `localhost:9092` and `--cdc kafka`. Status PASSED, 42 rows, 0 `agree_fresh` failures, `n` 1000000, `n_dests` 2, one `run_id`. Against `e8_1m_final` and `e8_1m_r7` on `system`, `session`, `turn`, `agree_fresh`, `n`, `workload`, `strategy`, `rows_scanned`, `bytes`, `n_result`, `n_fresh`, and `cls_f1`: 42 keys and 0 field diffs. The log has six `path=no_offsets` lines for session 0 and six `path=consume` lines for session 1. `KAFKA_CONSUME records=3905` was printed by `proposed` and `proposed_record`, which are the arms that call the closure.

The seed-7 medium 1M that belongs to this hash is `revision/infra/runs/e8_1m_r7/`. It is 42 rows, 0 `agree_fresh` failures, status PASSED. The completion's `code_sha256` is the same string. Compared with `revision/infra/runs/e8_1m_final/` (hash `453cb847…`) on `system`, `session`, `turn`, `agree_fresh`, `n`, `workload`, `strategy`, `rows_scanned`, `bytes`, `n_result`, `n_fresh`, and `cls_f1`: 42 keys match and there are 0 field diffs.

The `453cb847` file is not still on disk, so this is not a `diff -u` against that blob. It is every change from that freeze that is in the current `spark_recon.py`, with the current line numbers.

## `spark_recon.py` line by line

1. Lines 43–50, new `spark_master()`. The old line 40 was `SPARK_MASTER_URL = os.environ.get("SPARK_MASTER", "spark://127.0.0.1:7077")`. That default is gone. An empty `SPARK_MASTER` raises `SystemExit` before a session starts. The message names `spark://127.0.0.1:7077` only as the URL being refused.

2. Lines 929–935, `make_spark` no longer does `os.path.abspath` of a bare `python3` (which became `/opt/recon/app/python3`). It uses `RECON_PYTHON`, then `PYSPARK_PYTHON`, then `sys.executable`, and `shutil.which` only when the value is not already absolute.

3. Line 938, `master = spark_master()` instead of `os.environ.get("SPARK_MASTER", SPARK_MASTER_URL)`.

4. Lines 122–140, new `Metrics.wait_for_workers`. This was not in the `453cb847` file and not in the `8945315f` 1M. On a cluster run it polls Spark's REST `/executors` until the active non-driver hosts equal `E8_EXECUTOR_HOSTS`. It is called only when `E8_CACHE_DROP_HOOK` is set (line 1391). The local 1M does not set that hook, so this function did not run.

5. Lines 1107–1121, new `cache_drop_record()`. With no hook it returns `drop_os_cache()` (`skipped_macos` on this Mac). With a hook it requires one `host=dropped` token for `e8-m` and each host in `E8_EXECUTOR_HOSTS`, or it raises.

6. Lines 1123–1131, new `runtime_facts()`: `spark_master` from the environment with no localhost fallback, `executor_hosts`, `python_version`, `python_bin`.

7. Lines 1134–1146, new `cache_policy_for()`. `skipped_macos` is recorded as `fresh_spark_session_per_arm+os_page_cache_skipped_macos`. A string of `host=dropped` tokens is the all-hosts policy. The old constant `drop_os_cache_before_each_arm`, and the later `drop_os_cache_on_driver_before_each_arm` used while the value was `skipped_macos`, are not written for this Mac run.

8. Lines 1315 and 1322, `WORKLOAD workload=... n=... dests=... systems=...` printed after `load_workload` on generate and on run.

9. Line 1393, `cache_policy = cache_policy_for(os_cache)` after the drop for that arm, so the policy string matches the recorded result.

10. Lines 1448–1452, each row adds `n_dests`, `runtime_facts()`, and `observed_executor_hosts` (empty on the local 1M, the REST list on a cluster run).

11. Line 1523, the completion's `benchmark` object adds `n_dests`.

`live_executors` (line 973) is unchanged: it still calls `getExecutorMemoryStatus().keys()`, which is not iterable via Py4J on a real cluster. `e8_preflight_launch.py` still replaces only that function for `--phase preflight`. `--phase run` does not call it. `wait_for_workers` is a separate REST check used by the timed cluster path.

Do not edit `spark_recon.py` again without a new `code_sha256` and a new seed-7 medium 1M.
