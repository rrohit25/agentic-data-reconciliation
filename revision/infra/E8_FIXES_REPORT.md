# E8 review fixes

Local only. No cloud resources were created. The baseline snapshot under the old `data/parquet` paths was not used and was not deleted. The new runs wrote under `revision/infra/runs/`.

## 1. Duplicate `shuffle_s` crash

`Metrics.for_group` is the only writer of `shuffle_s` (`spark_recon.py:108-148`). `SparkSystem.turn` no longer puts that key in its info dict (`spark_recon.py:458`). The result writer refuses overlapping keys instead of passing both dicts into `dict()` (`spark_recon.py:1144`).

The real entry point, `python spark_recon.py --phase run --read-existing`, wrote JSONL. The first local attempt died with `ConnectionResetError` before a row was scored. `spark_recon.py:843` now pins `SPARK_LOCAL_IP` to `127.0.0.1` in local mode. The passing runs below used that setting.

## 2. Generate, manifest, stage, verify, run

`spark_recon.py --phase generate` writes Parquet and `manifest.json` (relative path, size, sha256, plus the CDC file hash) and refuses to write into an existing directory (`spark_recon.py:1001` and the generate branch above it). `--phase run` requires `--read-existing` (`spark_recon.py:999-1001`) and does not call `export_snapshot` or delete the tree.

`e8_up_draft.sh` formats `/dev/disk/by-id/google-data`, mounts it at `/mnt/data`, installs the pinned stack, and starts Kafka, the Spark master, and four workers. `e8_run_draft.sh` generates, checks the manifest on the master, compares `sha256sum` of the Parquet tree on `e8-w1` through `e8-w4` (`MASTER_SIG` around line 103), then runs `--phase scan-check --min-executors 4` before the timed run.

The four-worker compare and the four-executor scan were dry-run printed. They were not executed against live VMs.

## 3. Metrics

`hash_s` is now `digest_agg_s`: elapsed time of the digest aggregation action, which can include scan, scheduling, and shuffle (`spark_recon.py:388`). `shuffle_s` is the sum of stage `shuffleWriteTime` when every completed stage includes that field (`spark_recon.py:145`). If any completed stage omits it, the value is null and `shuffle_write_time` is `"missing"` (`spark_recon.py:148`). Nothing requires `shuffle_s <= wall_s`. `wall_s` stays the headline.

On the passing 2,000-row run, 33 rows had a numeric shuffle-write time and 9 filter or narrow rows had null. None of those nulls were stored as 0.

## 4. Residue gate

Every arm is compared to the emulator `AlwaysRerun` residue multiset (`dest`, `txn_id`, class, partition, cents, service, merchant). Counts and up to three example rows are saved in the mismatches file. The proposed digest fetch uses `faithful_projected` (`spark_recon.py:226`, called at `spark_recon.py:391`) instead of the old classifier. A mismatch sets status `FAILED` and reason `residue_mismatch` (`spark_recon.py:1188`) and does not delete the JSONL. `promote_next_seeds` stays false (`spark_recon.py:1223`). Planted-label F1 is still on the row and is not the gate.

## 5. Completion and teardown

Paths include `run_id` and seed: `e8_<run_id>_seed<seed>.jsonl`, `.completion.json`, `.mismatches.json`. `write_atomic` (`spark_recon.py:661`) writes the completion only after the JSONL is fsynced. The record has `jsonl_sha256`, `code_sha256`, `manifest_sha256`, `run_id`, and `seed`. An exception writes `FAILED` as well, so the poller in `e8_run_draft.sh` stops on either terminal status. `e8_down_draft.sh` checks the Mac copy of the JSONL and the driver log against those hashes before any delete. Both scripts state that the budget is only an alert and that $2.20/h is an estimate.

## 6. Fairness

Arm order is `seed % 6` (`rotated_arms`). Each arm gets a new SparkSession. Rows record `arm_order`, `arm_position`, and `cache_policy=fresh_spark_session_per_arm` (`spark_recon.py:1091`). The OS page cache was not dropped (`os_page_cache=not_dropped`). The spec calls E8 a replacement distributed evaluation.

## Smoke tests (real entry point, n=2,000, seed 7, both E2 sessions, digest forced)

| Run | Rows | Unique | Status | Residue mismatches | Exit |
| --- | --- | --- | --- | --- | --- |
| `smoke_pass3` | 42 | 42 | PASSED | 0 on all six arms | 0 |
| `smoke_inject` | 42 | 42 | FAILED `residue_mismatch` | `conv_locked`: 1, other arms 0 | 2 |
| `smoke_fail` | 1 | 1 | FAILED `RuntimeError: forced failure` | 0 | 2 |

The inject and fail JSONL files were kept. `promote_next_seeds` is false on all three because n is 2,000. The pass completion's `jsonl_sha256` matched a re-read of the file. Proposed turn `t1_initial` was strategy `digest` and agreed. Proposed turn `t7_tighter_bound` was `digest+reuse` and agreed.

## 1,000,000-row run (real entry point, default digest threshold)

`revision/infra/runs/e8_1m/`, run id `e8_1m`, seed 7, workload medium, both sessions, six arms. Completion `PASSED`, 42 unique rows, every `agree_fresh` true, including proposed `t1_initial` (`digest`) and `t5_after_update` (`digest+reuse`). `promote_next_seeds` is false because the threshold for promotion is 10,000,000 rows. This is not the cloud pilot.

## Shellcheck and dry-run

`bash -n` passed on `e8_up_draft.sh`, `e8_run_draft.sh`, and `e8_down_draft.sh`. `shellcheck` (Homebrew) exited 0 with no findings. `E8_DRY_RUN=1 E8_GCLOUD=echo` printed `compute` and `storage` commands and the remote mount, install, and worker scripts. It did not invoke the real `gcloud` binary. The down dry-run printed the instance, disk, and bucket deletes after a line saying it would verify hashes first.

## Not fixed, or not executed

- The four-worker manifest compare and the four-executor scan have not run on a cluster. The local runs used `local[2]`.
- The OS page cache was not dropped. Fresh SparkSessions are the cache control that was measured.
- `promote_next_seeds` is deliberately false below 10,000,000 rows, so neither the 2,000-row pass nor the 1,000,000-row pass unlocks seeds 8 and 9.
- The 1,000,000-row completion's `code_sha256` is the source hash at the time of that run. `SPARK_LOCAL_IP` (`spark_recon.py:843`) was added after it.
- No drift-injected workload was added. Agreement is on the default generator, which does not plant cross-partition drift.

## Round 2

1. **Deploy.** `e8_deploy_draft.sh` tars the sources and `tools/jars` on the laptop and `gcloud compute scp`s that tar to all five VMs. Each VM must print the same `bundle_sha256` (`spark_recon.py:680`) before a job starts. The master does not ssh to workers. A 10M tree is copied the same way because the master has no gcloud identity. That is the worse path for bandwidth and the one that can actually run.

2. **Status file.** `e8_remote_wrapper.sh:56` writes one `STATUS.json` from an `EXIT` trap, including the stage, exit code, and hash of the closed log. `e8_poll_status.sh` waits only on that file, with a timeout. A Python completion alone does not end the wait. Local cases, all with the log kept:

| Case | Wrapper exit | Poll exit | Status |
| --- | --- | --- | --- |
| staging failure | 4 | 2 | FAILED stage=staging |
| scan failure | 5 | 2 | FAILED stage=scan-check |
| benchmark crash | 6 | 2 | FAILED stage=run |
| success | 0 | 0 | PASSED stage=run |
| completion file only, no STATUS.json |  | 3 | timeout |

3. **Preflight.** `spark_recon.py:911` `preflight_read` waits for the expected workers, then a Spark job returns the hostnames of tasks that opened a Parquet row. `E8_PHASE=preflight` in `e8_run_draft.sh:85` generates the 2,000-row fixture and stages it before any 10M generate. A local run with the machine's own hostname returned `PREFLIGHT_OK`. Four live workers were not available here.

4. **Seeds 8 and 9.** `e8_run_draft.sh:37` requires `E8_PILOT_COMPLETION` and `E8_PILOT_RUN_ID`. `e8_require_pilot.py` checks that file's result hash, current `code_sha256`, the six-arm set, 42 rows, `n >= 10000000`, and the E2 benchmark fields. A glob of any seed-7 file is not accepted.

5. **Page cache.** Before each arm, outside `wall_s`, `drop_os_cache` (`spark_recon.py:1019`) runs `sync; echo 3 | sudo tee /proc/sys/vm/drop_caches` on Linux and records `skipped_macos` on this Mac. The cloud script issues that command on all five VMs before each arm (`e8_run_draft.sh:56`). Follow-up turns stay on that arm's SparkSession. `cache_policy` is `fresh_spark_session_per_arm+drop_os_cache_before_each_arm`.

6. **Drift scope.** The default generator does not plant a shifted hour. The 1M agreement does not cover that case. See the port below.

`bash -n` passed. `shellcheck` exited 0. `E8_DRY_RUN=1 E8_GCLOUD=echo bash e8_pipeline_draft.sh` printed, in order: up, deploy, preflight, generate, per-arm cache drop and run, finalize, collect, down. No real gcloud call.

## Port of the landed recon fixes

`recon/` was not edited.

- The materialized view filters only when `version_token` of the stored spec still matches (`spark_recon.py:475-479`). A refresh stores the new token (`spark_recon.py:490`). Equal `T` alone is not enough. A float hour is `unsupported` (`spark_recon.py:468` and `:504`). Numpy integer bounds are converted to Python `int` before a turn (`spark_recon.py:1322`).
- After assembly, `drift_guard` is timed as `guard_s` (`spark_recon.py:595-608`). `probe_bytes` and `key_probes` are copied onto the row. `spark_e2.py` records `probe_bytes` on its validation row. The partition cache still stores the pre-guard slice. The returned residue is the guarded assembly. A narrow of `last_res` is a filter of that already guarded residue, not a raw cache piece.
- `tests/test_spark_cross_partition.py` passed. A Spark scan of hour 10 alone plus hour 20 alone produces an attribute mismatch and the other copy. `drift_guard` then returns only `DUPLICATE`, with `rematched >= 1`. The full Spark proposed turn on the same rows also returns only that duplicate, matching `recon.Proposed`, including a recompute that reuses the pre-guard cache. A float hour returns `unsupported`. The window-wide join already sees both copies, so that turn's `key_rematched` can be 0. The partition-local scan is the check that the guard is what removes the extra class.

## 1M rerun on this code

`revision/infra/runs/e8_1m_ported/`, run id `e8_1m_ported`, seed 7, 1,000,000 rows, both E2 sessions, six arms.

- Status `PASSED`, 42 unique rows, 0 residue mismatches, including proposed digest turns.
- `code_sha256` `c3ef0b9005897f1d08406e0af0c6ab67aeeb7f236d22b69dc8469680d22cc0a5`, equal to `code_sha256()` after the run.
- `jsonl_sha256` `95bda602e6a354dfc036c3057272810ce1151b2df3d5cfd66783353f19be4b16`.
- `os_page_cache` is `skipped_macos`.
- `promote_next_seeds` is false because n is 1,000,000, not 10,000,000.
- Earlier 1M completions are not this fingerprint. Byte totals from those runs are not claimed to be unchanged.

The 1M run is still co-partitioned. It is not the cross-partition proof. That proof is the local Spark test above.

## Round 3

`revision/review/CODE_REVIEW_R3.md` is a NO-GO on the tree that kept non-completed source rows and then marked every closed row with no destination as `MISSING`. That tree's 1M completion (`e8_1m_frozen`, `code_sha256` `50e805f0…`) is `FAILED` on the seven proposed turns and is not a result of this tree. The published port (`c3ef0b90…`) filtered to completed rows before the digest. R3 is right that a destination copy of a non-completed key must be `UNRESOLVED`, so this fix does not go back to that filter.

`src_df` keeps `state` and `completed`. `faithful_projected` matches `faithful_record`: `MISSING` only for a completed eligible key that is closed and absent, `UNRESOLVED` when a non-completed key has a destination row. The source digest hashes that state. The hash function is still `xxhash64`, not the emulator's `mix64`. A false-clean bucket would fail the residue gate; this run did not have one. The emulator E2 tables were not rerun. They do not use this Spark frame. The Spark digest rows are the 1M proposed turns below.

`tests/test_spark_cross_partition.py::test_digest_noncompleted_matches_record_and_recon` plants a closed pending source key. With no destination row the residue is empty on Spark digest, Spark `always_rerun`, and `recon.Proposed(digest_mode="always")`. With a destination copy all three return one `UNRESOLVED`.

Teardown no longer ends in `|| true`. Instances are deleted one name at a time, with one retry. A failed list is retried and then `LEFTOVER_UNKNOWN` (exit 1). Names that remain are deleted again. `trap '' INT TERM` is set for the whole teardown, in `e8_down_draft.sh` and in the pipeline exit trap, so a second interrupt does not stop the deletes. If teardown or the log copy fails, the pipeline exits non-zero even when the benchmark passed. The exit trap copies results and the driver log through `gcloud` when `E8_GCLOUD` is unset, and it does that before the deletes. A `FAILED` poll exits before the run script's own copy; the trap is what copies.

Every create passes `--max-run-duration` (default `3h`, `E8_MAX_RUN_DURATION`) and `--instance-termination-action=DELETE`. Data disks stay `auto-delete=yes`. The bucket gets a one-day Delete lifecycle. The spec states that this backstop is not a substitute for the scripted teardown, and that the budget is still only an alert. Preflight ssh and scp are bounded by `E8_SSH_TIMEOUT_SEC` (default 900). The remote script fails the job if `STAGED` is still missing after 3600s. Hostname capture keeps the first line only.

`shellcheck` exited 0. No real `gcloud` call. The shim modes and the pipeline exit codes:

| Case | Exit | What the log shows |
| --- | --- | --- |
| success | 0 | 5 creates with `--max-run-duration=3h` and `DELETE`, lifecycle update, 5 instance deletes, `TEARDOWN_CLEAN` |
| preflight_fail | 1 | `PREFLIGHT_FAIL`, then the same deletes and `TEARDOWN_CLEAN` |
| hang | 1 | `POLL TIMEOUT` at 2s, then deletes and `TEARDOWN_CLEAN` |
| partial_create | 1 | `CREATE_FAILED` on the third `instances create` (`e8-w2`), then deletes of all five names and `TEARDOWN_CLEAN` |
| auth_list | 1 | 5 deletes, each list retried, `LEFTOVER_UNKNOWN`, `TEARDOWN_FAILED` |
| delete_leftover | 1 | `DELETE_FAILED` and `DELETE_RETRY`, listing still contains `e8-m`, second delete, `TEARDOWN_LEFTOVER` |
| benchmark_fail | 1 | `E8_GCLOUD` unset; `gcloud` on `PATH` is the shim. `remote job FAILED`. Results and driver-log `scp` are the two lines immediately before `instances delete` |
| ctrl_c | 0 | Two `SIGINT`s after the first instance delete had started. All five deletes finished. `TEARDOWN_CLEAN` |

Logs are under `revision/infra/dryruns/`.

## Local tests on this tree

`pytest` on `tests/test_reuse_correctness.py`, `tests/test_e1_scoring.py`, and `tests/test_spark_cross_partition.py`: 32 passed. Refinement, 200 pairs: safe 105, mismatch 0; unsafe 93, accepted 0.

## 1M on the final tree

`revision/infra/runs/e8_1m_final/`, run id `e8_1m_final`, seed 7, workload medium (1,000,000 rows), both E2 sessions, six arms, `local[2]`. Regenerated Parquet, then `--phase run --read-existing`. Exit 0.

- Status `PASSED`. 42 rows, 42 unique. Residue mismatches 0 on all six arms. No `agree_fresh` false.
- Proposed `t1_initial` is `digest` and agrees. Proposed `t5_after_update` is `digest+reuse` and agrees.
- `code_sha256` `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`, equal to `code_sha256()` after the run.
- `jsonl_sha256` `54df623a4246c2acfdaf0da4fa53947a9d715de95cbc6bb2c064c6ff1b01f7a4`, equal to a re-read of the JSONL.
- `os_page_cache` is `skipped_macos`. `promote_next_seeds` is false because n is 1,000,000.
- `recon/` was not edited.

`spark_recon.py` and `spark_e2.py` stay frozen on `code_sha256` `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`. The 1M run is still co-partitioned. The cross-partition proof is the local Spark test, not this run.

## Preflight-only live check

`E8_MODE=preflight` stops `e8_pipeline_draft.sh` after `PREFLIGHT_PASS`. The exit trap copies the preflight log and the hostname file and does not require benchmark results or the timed driver log. Shellcheck was clean. Fake-cloud dry runs: preflight-only success exited 0 with `PREFLIGHT_PASS` and `TEARDOWN_CLEAN` and did not start `--phase run`; preflight-only failure exited 1 with `PREFLIGHT_FAILED`, then the same teardown.

The live attempt in `YOUR_GCP_PROJECT_ID`, zone `us-central1-a`, did not reach deploy or preflight. `CPUS_ALL_REGIONS` is 32. The spec shape is 40 vCPUs. `e8-m`, `e8-w1`, `e8-w2`, and `e8-w3` were created. `e8-w4` was refused. The exit trap deleted those instances, the unused `e8-w4-data` disk, and the bucket. Wall clock 2026-12-15 04:20:11Z to 04:23:26Z. A second live attempt was not started, and the 10M benchmark was not started.

Post-teardown listings are in `revision/infra/runs/e8_preflight_live/`. Instances, disks, and addresses: `Listed 0 items.` Buckets: `gcloud storage ls` returned `One or more URLs matched no objects.` Firewall rules left in the project are the four `default-allow-*` rules that were already there.

## Quota 48 and the second live attempt

Quota preference `projects/YOUR_GCP_PROJECT_ID/locations/global/quotaPreferences/e8-cpus-all-regions-48` was approved. `stateDetail` is `Quota request approved to 48`. Effective `CPUS_ALL_REGIONS` reads 48. us-central1 `CPUS` and `N2_CPUS` were already 200.

The one cluster attempt is `revision/infra/runs/e8_preflight_live2/`. All five VMs were created. The mount script on `e8-m` printed `NFS_MOUNTED` and exited 1 before deploy or preflight. There is no fingerprint and no `PREFLIGHT_PASS`. Wall clock 2026-12-15 04:50:56Z to 04:54:05Z. Teardown deleted the five instances and the bucket. Post-teardown instances, disks, and addresses are `Listed 0 items.` A second cluster attempt was not started.

## Mount check and gcloud Python

The scripts never mounted NFS. The only NFS command was a guard in `e8_up_draft.sh`: `findmnt -t nfs && { echo NFS_MOUNTED; exit 1; }`. It was there because `E8_INFRA_SPEC.md` says the old shared filesystem must not come back (`findmnt -t nfs` prints nothing before a timed turn). The spec still says that. It was not edited.

util-linux `findmnt` turns tree mode on by default and `-t` does not turn it off. `create_treenode()` returns 0 after walking the mount table even when the type filter added no rows, and `main` exits 0. `e8_preflight_live2/pipeline.log` is that case: `mkfs.ext4` finished, `findmnt` printed nothing, then `NFS_MOUNTED`. The pd-ssd format had succeeded. The exit status was not evidence of an NFS mount.

`e8_mount_data.sh` now formats and mounts each VM's own `/dev/disk/by-id/google-data` at `/mnt/data`, logs the cause of a missing device, mkfs failure, mount failure, nfs/nfs4 line, or non-ext4 fstype, and treats NFS as present only when `findmnt -l -n -t nfs,nfs4` prints a line. Staging text in `e8_run_draft.sh` says the laptop writes each worker's own `/mnt/data` disk. `e8_pipeline_draft.sh` exports `CLOUDSDK_PYTHON=/opt/homebrew/bin/python3.13` and exits if `gcloud storage --help` cannot load. `spark_recon.py` and `spark_e2.py` were not edited. `code_sha256` is still `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`.

`shellcheck` exited 0. `e8_mount_logic_test.sh`: five cases passed (empty nfs list, a logged nfs line, missing device, mount failure, non-ext4 fstype). Fake-cloud preflight dry run `dryruns/mount_stage`: exit 0, `GCLOUD_STORAGE_OK`, list-mode findmnt, scp onto all four workers' `/mnt/data/parquet`, `PREFLIGHT_PASS`, `TEARDOWN_CLEAN`, no `workload large` and no `--phase run`. No cloud resources were created for this fix.

Spec sentences that still mention NFS, left as written: the opening comparison with the submitted NFS run, "No NFS server and no NFS client", the instruction to delete the old NFS unit, "`findmnt -t nfs` prints nothing", and the tables that contrast the old stall with local `pd-ssd` reads. The empty-output requirement is what the list-mode check implements. The spec's plain `findmnt -t nfs` command is not an emptiness test, because that command's exit status is 0 when it prints nothing.

## Preflight live3

`revision/infra/runs/e8_preflight_live3/`, 2026-12-15 05:01:47Z to 05:12:44Z. All five VMs logged `MOUNT_OK source=/dev/sdb fstype=ext4 target=/mnt/data`. Deploy stopped on `e8-m`: laptop `code_sha256` `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`, VM `f0613e4b5f632d57f7802162364605bf8302eff7f1bded57ecf58e32c3fa886d`. macOS tar put AppleDouble `._*.py` sidecars in the bundle; Debian extracted them, and `code_sha256()` hashes every name ending in `.py`. No preflight, no second attempt. Teardown left no instances, disks, addresses, or buckets.

## Bundle allowlist and live4

`code_sha256()` now hashes eight named files only. On the Mac tree that is the same set as before; the value changed because `spark_recon.py` itself changed. New frozen value, checked on the Mac and on a plain extract of the tarball: `65bb78b99a91b2d27eaf274b1debc8aafcbd4dd195c6f7fa9fdaf6c552623db2`. Bundle `817da9d3775eb94326cfa2bc4090806ee6c94f80a28863c50b760883989da5ba`. macOS bsdtar rejects `--mtime`, so the archive is ustar written with mtime 0, uid/gid 0, and no xattr headers. The pipeline runs that gate before creating VMs.

`e8_preflight_live4` (05:18:43Z–06:53:28Z, resources left up after the script died): all five hosts printed `FINGERPRINT_OK` for that hash. Each VM mounted its own ext4 disk at `/mnt/data`. The master generated 988 Parquet files there. Staging `scp` then died with `Can't assign requested address` / exit 255, and teardown could not resolve `compute.googleapis.com`. The five instances were deleted once DNS returned. No worker hostname and no Parquet read. Post-teardown instances, disks, and addresses are empty. No second attempt.

## Freeze restored, staging off the laptop

The only edit to `spark_recon.py` after the 1M freeze replaced `source_files()`'s walk with an allowlist and skipped `._*` jars. That changed `code_sha256` to `65bb78b9…` because the file bytes changed, not because the Mac tree contained a sidecar. Those helpers now live in `revision/infra/recon_fingerprint.py`, which the hasher does not walk. `spark_recon.py` is back to the walk. `code_sha256` is `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22` again. No benchmark logic changed, so the 1M result still belongs to this hash. The 2026-12-14 baseline snapshot is the submitted tree; `diff -q` says its `spark_recon.py` is not this frozen file.

The master now pushes Parquet to each worker with `tar` over ssh on the internal IP (`e8_stage_push.sh`). The laptop only starts that copy and polls `stage.status`, and a failed poll is retried instead of killing the copy. `e8_pipeline_launch.sh` runs the pipeline under `caffeinate -dimsu` and `nohup`. Teardown retries DNS and link errors with backoff for up to 30 minutes (`E8_TEARDOWN_WAIT_SEC`), then lists. Preflight sets `--max-run-duration=75m`. A full run stays at 3h until a 10M budget is measured. No cloud resources were created for this round.

Dry runs, shellcheck clean: preflight internal stage exit 0 with `75m`, `STAGE_OK`, `PREFLIGHT_PASS`, no laptop Parquet scp. `net_drop_stage` logged `STAGE_POLL_RETRY` then `STAGE_OK` and `PREFLIGHT_PASS`. `dns_teardown` logged `DNS_RETRY` then `TEARDOWN_CLEAN`. Full mode still uses `3h` and reaches the benchmark step. `hang` and `benchmark_fail` still exit 1 and tear down. Mount logic tests still pass. The bundle gate still matches the laptop and the plain extract at `453cb847…`.

## Preflight live5

`code_sha256` before launch was `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`. Quota `CPUS_ALL_REGIONS` was 48 with usage 0. No instances or disks. One preflight (`E8_MODE=preflight`, seed 7) via `e8_pipeline_launch.sh`. All five VMs reached `MOUNT_OK` ext4 at `/mnt/data`, and the up script printed `MASTER_UP` and four `WORKER_UP` lines. Deploy then died on the first host: `gcloud crashed (ReadTimeout)` talking to `compute.googleapis.com` (read timeout 300) at `DEPLOY e8-m`. No fingerprint line from a VM, no manifest verify, no hostnames, no Parquet read, no 10M generate. Teardown deleted the five instances and the bucket (`TEARDOWN_CLEAN`). The stage private key was never created. Post-teardown instances, disks, and addresses are empty. No retry.

## After live5: plain ssh and a real Kafka check

`code_sha256` is still `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`. No hashed file was edited.

After the instances exist, one `gcloud` describe per VM records external and internal addresses. Deploy, stage, preflight, the benchmark copy, and log copy use `ssh`/`scp` with the generated key and `StrictHostKeyChecking=accept-new` against that file. `gcloud` remains on create, delete, describe, and list. Create retries a transport error up to five times and treats "already exists" as success. A remote nonzero exit, including a fingerprint or manifest mismatch, is not retried. Teardown still waits up to 30 minutes on DNS.

The master creates `/opt/kafka/logs` owned by the run user and sets `LOG_DIR`. `MASTER_UP` is printed only after `kafka-broker-api-versions.sh` gets a response from `localhost:9092`.

`shellcheck` exited 0. Dry runs: deploy ReadTimeout that recovers (one `RETRY` per ssh/scp, then `FINGERPRINT_OK` on all five and `PREFLIGHT_PASS`, exit 0); persistent deploy timeout (retries `1/5` through `4/5`, then teardown, no `PREFLIGHT_PASS`, exit 1); Kafka unhealthy (`KAFKA_UNHEALTHY`, no retry of that ssh, teardown, exit 1). Earlier cases still behave: net-drop stage, DNS teardown, preflight fail, partial create, auth list, delete leftover, hang, and benchmark fail. No cloud resources were created.

## R6 fixes, then live6

`code_sha256` is still `453cb8476f4577c498ae83bd78ee735d41aac652e43edb861dec58ebb83ede22`. No hashed file was edited.

`e8_ensure_key` writes `$E8_RUN_DIR/state.env` with the laptop key path, user, ssh-keys file, and run id. A later process loads that file inside the real ssh and scp path. A missing file prints `STATE_MISSING` and returns 1. `e8_retry` no longer treats `already exists` as success. Before create, the up script lists `e8-*` instances and disks and refuses if any name is returned. A create of an existing resource succeeds only when `created.txt` already names it and its `e8-run-id` label matches this run. The mount script formats an empty disk and writes `/mnt/data/.e8_run_id`. If `blkid` already sees a filesystem, it mounts read-only, accepts the disk only when that marker equals `E8_RUN_ID`, and otherwise exits `MOUNT_FAILED`. The master generates its own stage key. The laptop installs only the public half on the workers. `e8_stage_push.sh` shreds the master private key on exit, and the laptop checks `STAGE_KEY_REMOVED` after `STAGE_OK`. The laptop private key stays in the run directory.

`shellcheck -x` exited 0. `e8_mount_logic_test.sh` passed the earlier five cases plus an existing filesystem without a marker (refuse) and a marker for this run (keep, no second mkfs). `e8_ssh_integration.sh` refused a missing state file, loaded the key path in a second process, and used `e8_ssh` and `e8_scp` against a local sshd (`SSH_INTEGRATION_OK`). Dry runs: preflight success exit 0 with `75m`, `STAGE_KEY_REMOVED`, `PREFLIGHT_PASS`, `TEARDOWN_CLEAN`, and no scp of the private key; deploy timeout recover exit 0; persistent timeout exit 1; Kafka unhealthy exit 1 with no retry of that ssh; net-drop exit 0; DNS teardown exit 0; preflight fail, partial create, auth list, and leftover exit 1; full-mode interrupt-during-delete exit 0 with `3h` and `TEARDOWN_CLEAN`; benchmark fail exit 1; existing `e8-*` disk exit 1 with `REFUSE_EXISTING` and no `instances create`; hang-mode poll exit 1 with `POLL TIMEOUT` and `TEARDOWN_CLEAN`.

One preflight (`E8_MODE=preflight`, seed 7, `e8_pipeline_launch.sh`) into `revision/infra/runs/e8_preflight_live6/`. The project listed 0 instances and 0 disks before launch, and `CPUS-ALL-REGIONS` was still granted at 48. The bundle gate matched `453cb847…`. Up created the bucket, then `e8_refuse_existing` stopped the run. The list output was not a resource name. Both filtered lists printed `WARNING: The following filter keys were not present in any resource : name` on stderr, `e8_retry` joins stderr into the captured output, and the non-empty warning was treated as an existing `e8-*` resource. No instance, disk, or address was created. The bucket was deleted. Teardown listing is `TEARDOWN_CLEAN`. Wall time 23:59:09–23:59:44 local (35s). No VMs, so the $2.20/h cluster rate did not apply. Staging never started, so the master stage key was never created. The laptop key remains only in the run directory. No retry.

## Results copy, 2026-12-15

The first `gcloud compute scp --recurse` of `/mnt/data/results/<run_id>` failed with `scp: download .../: not a regular file`. The pipeline exited 1 before its own gate. The exit trap later copied enough of that tree to grade, then tore the cluster down.

`e8_copy_results.sh` replaces both directory copies (the success path in `e8_run_draft.sh` and the full-mode exit trap in `e8_pipeline_draft.sh`). On the instance it writes `e8_copy_manifest.txt` (sha256 and relative path of every file except the manifest), packs the directory into one `/tmp/e8-copy-<name>.tgz`, and the laptop scp's that one regular file. After untar, every manifest entry must exist with the same sha256, and every extracted file except the manifest must be listed. A missing file, an extra file, or a hash mismatch prints `COPY_VERIFY_FAILED` and exits 1. An empty directory prints `COPY_REMOTE_EMPTY` and exits 1. `E8_DRY_RUN=1` prints `COPY_DRY_RUN` and does not contact a VM.

`spark_recon.py` was not edited. `code_sha256` is still `86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d`. `e8_preflight_launch.py` was not edited, so `launcher_sha256` is still `2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840`. The copy script's sha256 after the path fix below is `0afd3486ac32d09ac3342a16e95079a0c09f9d59f0aac9423003c03a1d8914af`. The 32 pytest tests passed before the tiny VM. They do not execute this script.

The tiny VM test failed. `e2-micro` `e8-copytest` came up and the three dummy files were written. The packer hashed `./nested/a.txt` from the login directory because `cd` ran only inside the `find` process substitution, so `sha256sum` printed `No such file or directory` and the copy script exited before `COPY_VERIFY_OK`. The instance was deleted. The packer now `cd`s into the results directory before hashing. A later tiny VM, `e8-copy2`, ran this exact script (sha256 `0afd3486ac32d09ac3342a16e95079a0c09f9d59f0aac9423003c03a1d8914af`) and printed `COPY_VERIFY_OK files=3`. The script was not changed again for the 10M run. That run's copy printed `COPY_VERIFY_OK files=5`.

## E1 fairness cache key

`spark_recon.py` was not edited in this change. Its current sha256 is `2fc8aea2487717585992dd1ece8830d10a26c4c11f29f10198d8f52f746d28d4`.

`run_e1.py` sha256 `627bb339da84d31744f8aa0260fa8534b608960e6d014bd99efab1c58ffa1f44`. The cap4096 arm caches by `(method, schema, model, cap, shots, question_id)` and writes under `revision/E1/cap4096_json/`. `nl/structured.py` sha256 `b52c1fbcd6b102263d411db272d33c4ced075f1f3894a0cfd7dd9fd371ab9dec` was not changed for this key.
