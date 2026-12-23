# E8 infrastructure spec v4: replacement distributed evaluation

E8 is a replacement distributed evaluation of the six arms on one staged snapshot. It is not a patch on top of the NFS run. The drafts in `revision/infra/` create no cloud resources until a human sets `E8_DRAFT_EXECUTE`. The timed driver is `spark_recon.py --phase run --read-existing`. It does not regenerate or delete Parquet.

The monthly budget is an alert only. It does not stop VMs. **$2.20/h is an estimate**, not a cap and not a measurement.

The submitted cloud run is the thing being replaced. It used two `e2-standard-4` workers and one `e2-highmem-4` master, Parquet on the master exported over NFS, Kafka 4.1.2 and Spark 3.5.3 on the master, seed 7 only. The warm 10M digest turn in `results/gcp_large_job.log` line 30 took 2,542.07 s (`digest+reuse`, shuffle 155.5 MB, executor CPU 149.7 s, timers `kafka 40.9s digest 2121.6s open 222.4s`). Session 2 never started. `gcp/run_large_only.sh` polls 80 times and then deletes the VMs while the job is still `RUN`, and the instances were also created with `--max-run-duration=5h --instance-termination-action=DELETE`.

E8 reruns that comparison so a reviewer can check three things the last run cannot support: reads that are not NFS, every session finished, and at least three matched seeds, with timers that separate read, hashing, shuffle, Kafka, and wall time.

## 1. Choice of platform

Use self-managed VMs, the same software as `gcp/startup.sh` and `gcp/remote_up.sh`. Do not use Dataproc.

| Piece | Submitted run | E8 |
| --- | --- | --- |
| Spark | pyspark 3.5.3, standalone master, Java 17 | same |
| Kafka | 4.1.2, KRaft, one broker, `kafka-python==2.2.3` | same |
| Python pins | `numpy==2.4.6`, `pandas==3.0.6`, `pyarrow==26.0.0` | same |
| Extra jars | `tools/jars/`: `spark-sql-kafka-0-10_2.12-3.5.3`, `spark-token-provider-kafka-0-10_2.12-3.5.3`, `kafka-clients-3.4.1`, `commons-pool2-2.11.1` | same |
| Comparison code | `spark_recon.py` | same file, plus `faithful_record`, the E2 arms, and the versioned reuse checks |

Dataproc would put a different image, a different Spark build, and no Kafka 4.1.2 broker under the job, and it adds its own per-vCPU charge. The point of E8 is to rerun the submitted stack without the NFS and teardown bugs. That is a stronger reason than any small cost difference.

Zone: `us-central1-a`. Project: `YOUR_GCP_PROJECT_ID`. Quota checked after the billing upgrade: `CPUS` 200, `N2_CPUS` 200, `E2_CPUS` 24, `SSD_TOTAL_GB` 500, `IN_USE_ADDRESSES` 8, `INSTANCES` 24, all usage 0. Do not use e2 machines. Five 8-vCPU N2 VMs are 40 vCPU, which fits N2 and the overall CPU quota and does not fit E2.

## 2. Machine types

Five VMs, 40 vCPU, five external IPs (under the limit of 8), five instances (under the limit of 24).

| Role | Type | vCPU | RAM | Why |
| --- | --- | --- | --- | --- |
| `e8-m` master | `n2-highmem-8` | 8 | 64 GB | Holds the 10M generator and the Spark driver at the same time |
| `e8-w1` … `e8-w4` | `n2-standard-8` | 8 | 32 GB each | Executors only scan Parquet and shuffle |

The in-memory 10M E2 run peaked at about 7.2 GB RSS in the parent process (`revision/E2/E2.md`). `spark_recon.py` keeps that `Workload` object for the whole run and also starts a driver JVM (`SPARK_DRIVER_MEMORY` 8g on the last cloud run, which is about 10 GB RSS). Kafka and the Spark master sit on the same box. 7 GB + 10 GB + Kafka + OS is tight on 32 GB and comfortable on 64 GB. The master is therefore `n2-highmem-8`, not `n2-standard-8`.

Workers do not hold the generator. The submitted 10M full scan touched about 1.7 GB of Parquet and shuffled about 1.5 GB (`results/gcp_large_job.log`). The digest shuffle on that cluster was 330 MB cold and 156 MB warm. A 32 GB `n2-standard-8` is twice the RAM of the old `e2-standard-4` (16 GB) that already finished those scans. High-memory workers would add about $0.14/hour each and are not justified by those sizes.

Disks, so the 500 GB SSD quota is not spent on boot disks:

| Disk | Type | Size | Count | SSD quota |
| --- | --- | --- | --- | --- |
| Boot | `pd-balanced` | 30 GB | 5 | no (balanced) |
| Data, mounted at `/mnt/data` | `pd-ssd` | 64 GB | 5 | 320 GB of 500 |

`pd-ssd` is the worker-local SSD. It survives a stop, so a failed pilot can still be copied. Local SSD slices are 375 GB, are wiped when the VM stops, and are a worse place to leave the only copy of a result. 64 GB is enough: one 10M snapshot of billing plus four destinations was about 1.7 GB of Parquet files touched, and the driver keeps at most two snapshot directories.

No NFS server and no NFS client. Every VM is created with `--max-run-duration` (pilot default 3h) and `--instance-termination-action=DELETE`. Data disks stay `auto-delete=yes`. The bucket lifecycle deletes objects after one day.

## 3. Spark and Kafka

Driver and Kafka stay on the master, as in the submitted run. Workers run one Spark standalone worker each.

| Setting | Submitted cloud | E8 |
| --- | --- | --- |
| Executors | 2 | 4 (one per worker) |
| `spark.executor.cores` | 2 | 6 (leave 2 vCPU for OS and Python) |
| `spark.executor.memory` | 8g | 20g |
| `spark.driver.memory` | 8g | 12g |
| Worker process memory | `--memory 10g` on a 16 GB VM | `--memory 26g` on a 32 GB VM |
| `spark.cores.max` | 4 | 24 |
| `spark.sql.shuffle.partitions` | `max(8, 2*cores*executors)` = 8 | same formula = 48 |
| `spark.sql.adaptive.enabled` | true | true |
| Kafka partitions | 8 (`NewTopic`, `spark_recon.py`) | 8 |
| Replication | 1 | 1 |
| `acks` | 1 | 1 |
| `linger_ms` / `batch_size` | 20 / 1 MiB | same |

Shuffle partitions stay on the formula already in `spark_recon.py` (line 399). They are not a new hand-tuned value. Absolute seconds will not match Table 8b, which was two workers at 2 cores and 8g, and the paper must say so.

Kafka is one KRaft broker on the master, bound to localhost. The driver consumes CDC itself (`spark_recon.py` `changed()`). Workers do not talk to Kafka. Topics are `cdc.{run_id}.{system}`, one per billing plus each destination, created in the driver. Replication stays 1 because that is what the submitted run measured and because there is only one broker. Raising replication would change the Kafka time and is not an E8 question.

Spark block-manager and driver ports stay on the VPC internal network only. Do not open 7077, 8080, or 9092 to the public internet. External IPs exist so `gcloud compute ssh` and package install work. Use the default VPC. Internal TCP between these five VMs is enough. Same-zone traffic is the path for shuffle.

## 4. Storage

Two copies, with different jobs.

1. **GCS is the archive and the way bytes get onto the workers.** Bucket `gs://YOUR_GCP_PROJECT_ID-e8/` (name is a proposal; create it only when E8 is approved). Layout:

   ```text
   gs://…/parquet/seed=<seed>/large/T<T>/<system>/hour=<h>/part-0.parquet
   gs://…/manifest/seed=<seed>.json
   gs://…/results/e8_<seed>.jsonl
   gs://…/logs/
   ```

   The manifest lists every Parquet file, its byte size, and its sha256. All arms for a seed must record that same manifest id.

2. **Worker-local `pd-ssd` is what Spark reads during a timed turn.** Before the clock starts, each worker runs `gcloud storage rsync` of that seed onto `/mnt/data/parquet/`. `spark_recon.py` then reads `file://` paths only. The rsync is outside `wall_s`.

The paper should report the local `pd-ssd` numbers. The last cloud number mixed NFS wait into the digest timer: 2,122 s labeled digest, 150 s of executor CPU, 156 MB of shuffle. A local file read can be separated from hashing. GCS-direct reads would answer a different question (object-store latency) and would put GET time back into the read timer the way NFS did. One optional untimed check may read the same seed from `gs://` and must be labeled as such. It is not the headline.

Generation runs once per seed, on the master, writing to the master's `pd-ssd`, then rsync to GCS, then rsync to workers. Arms never regenerate. `export_snapshot` already runs once per session before the system loop, so arms in one process already share a snapshot. E8 keeps that and also pins the files by hash so a later process cannot silently rebuild them.

Delete the NFS mount unit from the old scripts. `findmnt -t nfs` must be empty on every VM before a timed turn.

## 5. Seeds, arms, sessions

Seeds **7, 8, and 9**, workload `large` (10,000,000 source rows, 4 destinations, 5 systems). These are the emulator seeds in `results/perf.jsonl`. They are not the E2 emulator seeds 7, 11, and 19. Do not mix those sets in one table. Seed 7 is also the only seed in the submitted cloud logs, so the pilot repeats it on purpose.

Same code fingerprint on every seed: sha256 of `spark_recon.py`, `spark_e2.py`, and `recon/*.py`, the pyspark version string `3.5.3`, and the Parquet manifest id. One generation per seed. Every arm reads that manifest.

The turn script is the E2 investigation in `recon/mv_baseline.py` `session_script`, selected with `spark_recon.py --e2-script --sessions 2`. It is not the old Spark script (`t1_reconcile`, `t2_amount`, `t4_narrow`, `t5_new_delay`). The old script's missing session 2 was an orchestration failure. E8 still must not delete VMs early, but the comparison the reviewers asked for is this script:

| Session | Turn | What it is | Maintenance |
| --- | --- | --- | --- |
| 0 | `t1_initial` | all destinations, 7 days, 6 h bound | materialize |
| 0 | `t2_narrow_amount` | amount at least 100,000 cents | filter |
| 0 | `t3_narrow_dest` | settlement only, same bound and amount | filter |
| 0 | `t4_delay_bound` | settlement, bound widened to 12 h | full refresh |
| 1 | `t5_after_update` | same 12 h settlement question after the next hour of destination updates | full refresh |
| 1 | `t6_narrow_hours` | last 72 h, same 12 h bound | filter |
| 1 | `t7_tighter_bound` | last 72 h, bound back to 6 h | full refresh |

Arms, all on Spark, same inputs:

| Arm | Rule |
| --- | --- |
| `full_batch` | submitted full scan |
| `conv_locked` | submitted locked record baseline |
| `proposed` | adaptive digest, versioned reuse, narrow, then the engine drift guard |
| `proposed_record` | record plus reuse, no digest, same version and drift rules |
| `always_rerun` | record comparison every turn, nothing kept (`recon/mv_baseline.py` `AlwaysRerun`) |
| `mv_full_refresh` | filter the stored residue on a refinement; otherwise recompute with that same record comparator (`MaterializedViewFullRefresh`) |

`always_rerun` and `mv_full_refresh` are `SparkSystem` names. Their record path is `faithful_record` in `spark_recon.py` (eligible source 32 bytes, other source keys 8, destination 23). A local `local[2]` run on 1,000,000 rows, seed 7, both sessions, agreed with the emulator fresh residue on every turn: `revision/infra/e8_validate_1m.json` (`pass: true`, 14 arm-turns, `only_arm = only_fresh = 0`). Filter turns on the view read 0 rows. Refresh turns recompute.

The Spark `proposed` arm now follows `recon/systems.py` `Proposed` on the three reuse fixes:

- A bound that is not a whole hour returns strategy `unsupported` and an empty residue (`hour_aligned`).
- A follow-up is served from the stored residue only when `is_refinement` holds and `version_token` matches the versions from `engine.install` (snapshot-version keys, not "same T" alone).
- Closed partitions are reused only when both the billing version and the destination version for that pid still match the cache (`_PartitionCache` rule).
- After a computed residue, `systems.drift_guard` re-compares missing and orphan keys. `key_rematched` is on the row.

The digest fetch classifies with `faithful_projected`, the same class rules as `compare_rows` on the rows of a dirty bucket. The record path, the open window, `always_rerun`, and `mv_full_refresh` use `faithful_record`. On the co-partitioned 1M check those residues matched the emulator fresh execution. Kafka is still timed on `proposed`; it is not the reuse key when versions are installed. The remaining proposed-arm gap is `drift_guard`, called at `spark_recon.py` after the partition-local residue is built. That call is the same function the cross-partition review found.

Agreement for the two E2 arms is the residue multiset `(dest, txn_id, class, partition, cents, service, merchant)` against `always_rerun`, plus classified F1 against planted labels. The wall-time claim is `proposed` against `mv_full_refresh` on these same turns. `always_rerun` is the cost of doing the view's refresh on every turn, including the filter turns.

A fixed arm order can warm the OS page cache for later arms. E8 rotates the arm list by `seed % 6`. Before each arm's first turn, and outside `wall_s`, the laptop runs `sync; echo 3 | sudo tee /proc/sys/vm/drop_caches` on all five VMs. The driver also drops the local page cache at that same point. On macOS that call is recorded as `skipped_macos` because there is no `drop_caches`. Follow-up turns inside the arm stay on the same SparkSession and the same residue cache. Each arm still gets its own fresh SparkSession. Rows record `arm_order`, `arm_position`, `cache_policy` (`fresh_spark_session_per_arm+drop_os_cache_before_each_arm`), and `os_page_cache`. Session 0 is the cold investigation. Session 1 is the destination-update investigation. Do not drop either.

Cross-partition drift is a separate claim from the 1,000,000-row agreement. The default generator sets `partition_drift` to 0, so that run does not place a destination copy in another hour. The Spark proposed arm calls the current `recon.systems.drift_guard` after it assembles partition slices, and the partition cache keeps the pre-guard slice. A local Spark test (`tests/test_spark_cross_partition.py`) plants an attribute mismatch in one hour and a second copy in another hour and checks that the returned residue is only the duplicate, matching `recon`. That test is the drift evidence. The 1M table is not.

## 6. Instrumentation

The submitted `digest_s` is not a hash timer. The record-level branch used to add its elapsed time to `digest_s`, which is why the 127 s retail turn is `record+reuse` with `digest 126.1s` in `results/gcp_job.log`. Record turns no longer do that. `digest_s` remains only as the wall clock of `digest_compare`. The fields below are the ones a table may cite.

| Field | What it covers |
| --- | --- |
| `wall_s` | `perf_counter` around the whole turn |
| `kafka_s` | driver Kafka read of this snapshot. 0 on `always_rerun`, `mv_full_refresh`, and on a narrow |
| `read_s` | driver time to count the persisted Parquet scan, plus the findings action on a record turn. 0 on a filter |
| `digest_agg_s` | elapsed time of the digest aggregation action. It can include scan, scheduling, and shuffle inside that action. 0 on record arms and on a filter. This replaces `hash_s` |
| `shuffle_s` | sum of task shuffle-write time (`shuffleWriteTime` on each completed stage, nanoseconds to seconds). Owned only by `Metrics.for_group`. Null when the REST response omits the field. Not required to be `<= wall_s`, because it sums parallel tasks |
| `rows_scanned`, `bytes` | source plus destination rows, and the emulator byte widths (32 / 8 / 23). 0 on a filter |
| `shuffle_read_bytes`, `shuffle_write_bytes`, `input_bytes`, `parquet_files_bytes`, `executor_cpu_s` | Spark REST, unchanged |

`wall_s` is the headline. `read_s` and `digest_agg_s` are pieces of that turn. `shuffle_s` is an aggregate of task time and may exceed `wall_s`. A missing `shuffleWriteTime` key is recorded as null, never as a silent 0. A filter turn has `read_s`, `digest_agg_s`, `rows_scanned`, and `bytes` at 0.

Also store `spark_app_id`, `job_group` (already `run_id-system-session-turn`), and the Spark job ids from `Metrics`. Logs:

- Driver stdout: `/mnt/data/logs/driver_seed<seed>.log` on the master, and a copy under `gs://…/logs/`.
- Spark master and worker logs: `/opt/recon/logs/` as today, copied at the end.
- JSONL: `/mnt/data/results/e8_seed<seed>.jsonl`, fsync after every row (the current `flush()` stays).

There is no shared `E8_COMPLETE.json`. Each run writes `e8_<run_id>_seed<seed>.jsonl`, `.completion.json`, and `.mismatches.json`. The completion file is replaced atomically only after the JSONL is fsynced. A PASSED record requires 42 unique `(system, session, turn)` rows and zero residue mismatches. Anything else, including an exception, writes status `FAILED` so a poller stops. The record includes `run_id`, `seed`, `jsonl_sha256`, `code_sha256`, `manifest_sha256`, per-arm mismatch counts, `arm_order`, and `cache_policy`. `promote_next_seeds` is true only for a PASSED run of at least 10,000,000 rows. Teardown hashes the Mac copy of the JSONL and the driver log before it deletes the staging bucket.

## 7. Pilot

Order:

1. **Small distributed read check, before any 10M generation.** `E8_PHASE=preflight` generates a 2,000-row fixture, the laptop copies it to the four workers, and `spark_recon.py --phase preflight` waits for four workers and requires each expected host to open Parquet. If it fails, stop and tear down. Do not generate the 10M tree. `E8_MODE=preflight` on `e8_pipeline_draft.sh` stops after `PREFLIGHT_PASS` and does not start the benchmark. That mode's exit trap copies the preflight log and the per-worker hostname file. It does not look for benchmark results or the timed driver log.
2. **Seed 7 at 10,000,000 rows**, both E2 sessions, six arms, one manifest. Arm order is rotated by `seed % 6`. The page cache is dropped on every node before each arm, outside `wall_s`. Each arm gets a fresh SparkSession. Follow-ups inside the arm stay warm.
3. **Seeds 8 and 9** start only when `E8_PILOT_COMPLETION` and `E8_PILOT_RUN_ID` name this seed-7 pilot. `e8_require_pilot.py` checks that path: status `PASSED`, `run_id` equal to the named id, seed 7, 42 unique rows, `promote_next_seeds`, `benchmark.n >= 10000000`, `workload=large`, two E2 sessions, the six-arm set, `code_sha256` equal to the current source hash, and `jsonl_sha256` equal to a re-read of the result file. Any other saved 42-row file is not enough. Their time budget is that pilot's measured `wall_s` sum, plus the same fraction again as slack.

Pass for seed 7, all of them:

1. The run-specific completion file exists on the master and, after copy, on the laptop. Status is `PASSED`.
2. JSONL has 42 unique rows.
3. Every arm has the seven E2 turns. `residue_mismatches` is 0 for every arm. Planted-label F1 is recorded and is secondary to that multiset check.
4. Every row has `wall_s`, `read_s`, `digest_agg_s`, `kafka_s`. `shuffle_s` is a number or null. There is no check that `shuffle_s <= wall_s`.
5. `digest_agg_s == 0` on the record arms. `mv_full_refresh` has `rows_scanned == 0` on `t2_narrow_amount`, `t3_narrow_dest`, and `t6_narrow_hours`. `always_rerun` does not.
6. `findmnt -t nfs` prints nothing. Reads during `wall_s` are `file:///mnt/data/...`.
7. The laptop JSONL sha256 equals `jsonl_sha256` in the completion file, and the driver log sha256 equals the files record.
8. The five VMs are still up after the copy. Deletion is `e8_down_draft.sh` and only after that hash check. A `FAILED` completion also stops the poller and allows teardown, so a failed pilot does not bill until someone notices.

Fail if any item fails. Leave the VMs and disks up. Do not rerun seeds 8 and 9 on a failed pilot.

A 2,542 s turn is a fail of the storage check only if NFS is mounted or the path is not local. If `digest_agg_s` is large on a local disk, that is a real result. The scientific claim is not a pass/fail of the pilot.

## 8. Orchestration

Drafts, refused unless `E8_DRAFT_EXECUTE=I_HAVE_READ_THE_SPEC`:

- `revision/infra/e8_up_draft.sh` creates the five VMs and disks, formats and mounts `/mnt/data`, installs the pinned stack, and starts Kafka plus the Spark master and four workers. It does not set a max run duration and it does not install NFS.
- `revision/infra/e8_deploy_draft.sh` copies the code and JAR bundle from the laptop to all five VMs and checks the fingerprint.
- `revision/infra/e8_run_draft.sh` is laptop-orchestrated. `E8_PHASE=preflight` is the small read check. `E8_PHASE=benchmark` generates 10M on the master, the laptop stages it, drops the page cache on every node before each arm, and runs that arm. The remote wrapper's `trap EXIT` (`e8_remote_wrapper.sh`) writes one `STATUS.json` (status, stage, exit code, hash of the closed log) as its last action. The laptop polls only that file, with `E8_POLL_TIMEOUT_SEC` as the bound. On timeout it copies whatever logs exist and tears the cluster down. A Python completion file alone does not end the wait.
- `revision/infra/e8_down_draft.sh` deletes instances, data disks, and the staging bucket only after the Mac copies match the recorded hashes. `E8_FORCE_TEARDOWN=1` is the override. The bucket is not the durable copy.

The bug being removed is `gcp/run_large_only.sh`: the loop `for i in $(seq 1 80)` falls through to `delete_vms` whenever the state is still `RUN`, and `delete_vms` runs on the way out. E8 has no iteration cap and no automatic delete. The laptop polls `STATUS.json` only, with a bounded timeout. A Python completion written earlier does not end that wait. An interrupt does not delete. A timeout copies the logs that exist and then tears the cluster down.

The laptop, not the master, copies bytes. The master has no gcloud identity and no route the scripts use to reach the workers. A 10M tree is about 2 GB. Pulling it to the laptop and pushing it to each worker is the copy path. GCS would add a second identity. Five VMs get the code and JAR tar the same way, and each must print the same `code_sha256` and the same `bundle_sha256` before a job starts. A mismatch aborts into teardown.

Every VM is created with `--max-run-duration` (pilot default `3h`, override `E8_MAX_RUN_DURATION` from the seed-7 time budget) and `--instance-termination-action=DELETE`. Data disks are `auto-delete=yes`. The staging bucket has a lifecycle rule that deletes objects after one day. Those are the backstop when the laptop dies or credentials expire. They are not a substitute for the scripted teardown. The pipeline exit trap copies logs with real `gcloud` (not only the dry-run shim) and then runs teardown. If teardown or the leftover listing fails, the pipeline exits non-zero even when the benchmark passed. A second interrupt during teardown is ignored until the deletes and the listing finish.

Also removed: `--instance-termination-action=DELETE`. A human who wants a backstop can stop the VMs later with the down draft. Stopped `pd-ssd` still bills; the cost section says to delete after the copy check, not to leave the cluster up.

## 9. Cost

Prices are on-demand, Linux, `us-central1`, no committed-use discount, no sustained-use discount (the run is hours, not a quarter of a month). VM hourly figures are the published N2 shapes as aggregated by Economize on 10 Dec 2026 (`n2-standard-8` $0.3885/hour) and 17 Nov 2026 (`n2-highmem-8` $0.5241/hour), matching the CloudQuell us-central1 CSV (`$0.388472` and `$0.524056`) and InstanceFinder's 14 Dec 2026 refresh for highmem (`$0.5241`). The authoritative sheet is [VM instance pricing](https://cloud.google.com/products/compute/pricing); re-read it before spending, because this spec does not call the billing API.

Disk and IP unit prices are from Google's own pages for Iowa:

- [Disk and image pricing](https://cloud.google.com/compute/disks-image-pricing): SSD `$0.000232877` per GiB-hour ($0.17/GiB-month), balanced `$0.000136986` per GiB-hour ($0.10/GiB-month).
- [VPC pricing](https://cloud.google.com/vpc/pricing): external IPv4 in use on a standard VM `$0.005` per hour.
- [Block storage product table](https://cloud.google.com/products/block-storage) lists the same $0.17 and $0.10 monthly figures for us-central1.

| Piece | Rate |
| --- | --- |
| 1 × `n2-highmem-8` | $0.5241/hour |
| 4 × `n2-standard-8` | 4 × $0.3885 = $1.5540/hour |
| 150 GiB `pd-balanced` boot | 150 × $0.000136986 = $0.0205/hour |
| 320 GiB `pd-ssd` | 320 × $0.000232877 = $0.0745/hour |
| 5 external IPv4 in use | 5 × $0.005 = $0.025/hour |
| **Cluster** | **$2.20/hour** |

GCS Standard storage is about $0.02 per GiB-month in this region, and same-region reads to Compute Engine are not billed as internet egress. Three seeds of Parquet are on the order of 15 GiB. Storage plus listing operations is under $1 for the month if the bucket is deleted with the cluster. It is not in the $2.20.

| Run | Wall time assumed | Cost at $2.20/hour |
| --- | --- | --- |
| Pilot, seed 7, six arms, seven E2 turns, plus generate and copy | 2 hours reserved | about $4.40 |
| Full run, seeds 7–9, local reads healthy (about 1 hour of cluster per seed plus setup) | 4 hours | about $8.80 |
| Full run if each full refresh stays slow, on the order of a minute rather than the old 42-minute NFS stall | about 8 hours | about $18 |

The E2 script is two sessions, not three, but `always_rerun` scans on all seven turns and `mv_full_refresh` scans on the four non-filter turns. That is more Spark work per seed than the old four-turn script, and less wall clock than a run that dies at 2,542 s. The 1M local check is not a cloud timing result: filter turns were ~0 s and refresh turns were a few seconds on `local[2]`.

The $150 monthly budget `recon 150 USD monthly` is an alert only. It will not stop or delete these VMs. The $2.20/h figure is an estimate from list prices. These are list prices before tax. They assume the VMs exist only while the run is going, and that disks and IPs are deleted the same day. A stopped VM releases an ephemeral IP but keeps billing for `pd-ssd` until the disk is deleted. Seed 7's measured runtime, not this estimate, is what budgets seeds 8 and 9.

Spot is cheaper and is not acceptable for the numbers that go in the paper. Published spot-style prices on the same secondary pages are about $0.233/hour for `n2-standard-8` and $0.314/hour for `n2-highmem-8`, roughly 40% off, plus a lower IP rate ($0.0025/hour). Spot can be taken back in the middle of a session. That is the same failure as deleting the VM at poll 80: a missing session and a timer that is not a finished turn. Spot is allowed only for a throwaway boot test that is not written into the result JSONL. The reported run is on-demand.

## 10. Teardown and check

After the pilot or the full run passes section 7 locally:

1. Confirm `revision/infra/runs/e8_seed<seed>.jsonl` sha256 matches GCS and the master.
2. Run the down draft (or the same commands by hand). It deletes, in order: the five instances, the five `pd-ssd` data disks, the five boot disks, any reserved static addresses named `e8-*`, and the bucket `gs://YOUR_GCP_PROJECT_ID-e8` including objects.
3. Then list, and expect empty:

   ```text
   gcloud compute instances list --project=YOUR_GCP_PROJECT_ID
   gcloud compute disks list --project=YOUR_GCP_PROJECT_ID
   gcloud compute addresses list --project=YOUR_GCP_PROJECT_ID
   gcloud storage ls --project=YOUR_GCP_PROJECT_ID
   ```

4. Quotas `CPUS`, `N2_CPUS`, `SSD_TOTAL_GB`, and `IN_USE_ADDRESSES` in `us-central1` should be back at usage 0.

Do not delete the default VPC. Do not delete the billing budget.

## 11. Risks

| Risk | What we do |
| --- | --- |
| NFS stall counted as digest time | No NFS. Timed reads are `file://` on `pd-ssd`. `read_s` and `digest_agg_s` are separate from `wall_s`. |
| A failed run keeps billing | A terminal `FAILED` completion stops the poller. Teardown still requires the Mac copy. |
| Seed 7 treated as three seeds | JSONL must contain seeds 7, 8, and 9 before a paper table is filled. The pilot is seed 7 only and is labeled pilot. |
| `digest_s` still includes record-path time | Record turns no longer add themselves to `digest_s`. `digest_agg_s` is the digest-aggregation elapsed time. |
| Master OOM while generating 10M and holding an 8–12 GB driver | Master is 64 GB. If generation RSS exceeds 40 GB, stop and do not resize onto e2. |
| SSD quota | Data disks are 320 GB of 500. Boot disks are balanced, not SSD. |
| E2 arms compared using the emulator wall times | The cloud rows must be the Spark arms. The 1M file is a residue check, not the wall-time result. |
| Spot preemption | On-demand for any row that is kept. |
| Bucket left behind after a cheap VM delete | Down draft deletes the bucket. A leftover bucket is the check in section 10. |
| Times compared with Table 8b as if the cluster were the same size | E8 is 4×6 executor cores against the old 2×2. The paper states the sizes side by side. |

## 12. What a second-opinion reviewer should check

1. The result file's seeds are exactly 7, 8, and 9, and each arm has all seven E2 turns (`t1_initial` through `t7_tighter_bound`). A file that only has seed 7 is the pilot, not the rerun.
2. `findmnt` evidence, or the driver log paths, show `file:///mnt/data` and no NFS. A `gs://` path inside `wall_s` is the optional check, not the table.
3. Every row has `wall_s` as the headline, plus `read_s`, `digest_agg_s`, and `kafka_s`. `shuffle_s` is present or null. `digest_agg_s` is 0 on the record arms.
4. `proposed` and `proposed_record` used the same Parquet manifest hash.
5. `cls_f1` is 1 on every finished row. A missing session is not a finished row.
6. Machine types in the log banner are `n2-highmem-8` and `n2-standard-8`, not e2.
7. Spark is 3.5.3 and Kafka is 4.1.2, replication factor 1, 8 partitions. A Dataproc image id means this spec was not followed.
8. The copy on the reviewer's disk matches `jsonl_sha256` in that run's completion file, and the completion is older than the VM deletion in the down log.
9. All six arms, including the proposed digest path, match the fresh residue multiset. A local 1,000,000-row run through `spark_recon.py` did that (`revision/infra/runs/e8_1m/`). Filter turns of the view have `rows_scanned = 0`. `always_rerun` on those same turns does not. A mismatch keeps the JSONL and writes `FAILED`, which blocks seeds 8 and 9.
10. The cluster is gone: instance, disk, address, and bucket lists are empty, and the $150 budget was not the thing that deleted the VMs.
