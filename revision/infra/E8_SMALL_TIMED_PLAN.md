# Prepared small timed run (not started)

Do not launch this until Rohit approves. It is not the 10M benchmark. No cloud command was run to produce this page.

## Command

```bash
cd revision/infra
E8_MODE=full \
E8_DRAFT_EXECUTE=I_HAVE_READ_THE_SPEC \
E8_RUN_ID=e8_timed_1m \
E8_RUN_DIR="$PWD/runs/e8_timed_1m" \
E8_BENCH_WORKLOAD=medium \
E8_MAX_RUN_DURATION=90m \
bash e8_pipeline_launch.sh 7
```

`E8_BENCH_WORKLOAD` is required. The remote script does not default to `large`, and it does not pass `--n` or `--dests`. `WORKLOADS["medium"]` in `run_perf.py` is 1,000,000 rows and 2 destinations (3 systems: billing plus those two). That is the same shape as `e8_1m_r7` and `e8_1m_final`. After the copy, the laptop passes that same pair to `e8_require_pilot.py` (`--n 1000000 --n-dests 2`). There is no `--n 10000000` default on that line.

A later 10M seed-7 run, which this command is not, has to set `E8_BENCH_WORKLOAD=large` itself. `WORKLOADS["large"]` is 10,000,000 rows and 4 destinations. There is no silent fallback to that.

The driver prints `WORKLOAD workload=medium n=1000000 dests=2 systems=3` and stores `n`, `n_dests`, and `systems` on each row.

`code_sha256` for the sources this command would run is `86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d`. `bundle_sha256` is `ad6269247926e0044c2e65e9f344dbf2ad895ec14c32f5091b4099cc6d96ebdb`. `launcher_sha256` is `2b21e358375287ad4e575f5c6fb4a1e66976eba2ae1053a873b7c93523eaa840`. The previous freeze was `32604b51…` / `047f004e…`.

## What has to be true of the result

- `spark_runtime.env` is present and sets `SPARK_MASTER`, `SPARK_DRIVER_HOST`, `PYSPARK_PYTHON`, `RECON_PYTHON`, and `E8_EXECUTOR_HOSTS`. If it is missing, or if `SPARK_MASTER` is unset, the timed script exits before `spark_recon.py` starts.
- 42 rows, 6 arms × 7 turns, `agree_fresh` true on every row.
- `os_page_cache` is one `host=dropped` or `host=drop_failed` token per host. The policy string is chosen from that result, not from a claim that a drop happened when the value is `skipped_macos`.
- Teardown deletes only journaled names whose `e8-run-id` label matches. `--max-run-duration=90m` is the backstop.

## Cost

This is the same estimate as before, not a new measurement. Live9's five VMs took about 12 minutes. The local seed-7 medium run `e8_1m_r7` summed to 132.05 seconds of turn `wall_s` (`e8_1m_final` was 156.4 seconds). Allow 20 minutes to provision and deploy, 15 minutes to generate and stage, 20 minutes for the six arms, and 10 minutes to copy and delete: 65 minutes. At $2.20/h that is about **$2.40**. The 90-minute backstop is about **$3.30**.
