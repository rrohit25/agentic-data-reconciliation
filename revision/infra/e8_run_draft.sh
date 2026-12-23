#!/bin/bash
# Laptop-orchestrated run. The master never calls gcloud.
# E8_PHASE=preflight  small fixture, then stop and tear down on failure.
# E8_PHASE=benchmark  10M generate, stage, per-arm cache drop, benchmark.
# The laptop waits only on the wrapper status file, with a bounded timeout.
# The $150 budget is an alert only. $2.20/h is an estimate.
set -euo pipefail

if [[ "${E8_DRY_RUN:-}" != "1" && "${E8_DRAFT_EXECUTE:-}" != "I_HAVE_READ_THE_SPEC" ]]; then
  echo "Draft only. Refusing to start jobs or touch VMs." >&2
  exit 1
fi

# shellcheck source=e8_remote.sh
source "$(cd "$(dirname "$0")" && pwd)/e8_remote.sh"
# shellcheck source=e8_stage_lib.sh
source "$(cd "$(dirname "$0")" && pwd)/e8_stage_lib.sh"

PROJECT=YOUR_GCP_PROJECT_ID
ZONE=us-central1-a
SEED="${1:-7}"
PHASE="${E8_PHASE:-benchmark}"
ARMS="${E8_ARMS:-full_batch,conv_locked,proposed,proposed_record,always_rerun,mv_full_refresh}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
RUN_ID="${E8_RUN_ID:-e8s${SEED}_$(date +%s)}"
DEST="${E8_RUN_DIR:-${ROOT}/revision/infra/runs/${RUN_ID}}"
POLL_TIMEOUT="${E8_POLL_TIMEOUT_SEC:-21600}"
HOSTS=(e8-m e8-w1 e8-w2 e8-w3 e8-w4)
WORKERS=(e8-w1 e8-w2 e8-w3 e8-w4)
mkdir -p "${DEST}"

if [[ "${SEED}" != "7" ]]; then
  echo "Seed ${SEED} requires E8_PILOT_COMPLETION and E8_PILOT_RUN_ID for this seed-7 pilot." >&2
  if [[ -z "${E8_PILOT_COMPLETION:-}" || -z "${E8_PILOT_RUN_ID:-}" ]]; then
    echo "Refusing: set both to the explicit seed-7 completion path and its run_id." >&2
    if [[ "${E8_DRY_RUN:-}" == "1" ]]; then
      echo "DRY_RUN would check the copied completion against WORKLOADS['large'] (n and n_dests), six arms, 42 rows, sessions=2, e2_script."
      exit 0
    fi
    exit 2
  fi
  (cd "${ROOT}" && PYTHONPATH="${ROOT}" "${ROOT}/.venv311/bin/python" revision/infra/e8_require_pilot.py \
    "${E8_PILOT_COMPLETION}" "${E8_PILOT_RUN_ID}")
fi

echo "RUN_ID ${RUN_ID} PHASE ${PHASE}"

stage_from_master() {
  local remote_root="$1"
  local worker ip hosts pub
  echo "STAGE master pushes ${remote_root} to each worker over the internal network. The laptop does not carry the Parquet."
  hosts="${DEST}/e8_stage_hosts"
  : > "${hosts}"
  for worker in "${WORKERS[@]}"; do
    ip="$(e8_host_field "${worker}" 3)"
    if [[ -z "${ip}" ]]; then
      echo "STAGE_FAILED empty internal IP for ${worker}" >&2
      return 1
    fi
    printf '%s %s\n' "${worker}" "${ip}" | tee -a "${hosts}"
  done
  # The laptop key never leaves the run directory. The master makes its own
  # keypair; only the public half is installed on the workers.
  run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="mkdir -p /mnt/data/logs"
  pub="$(run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="rm -f /mnt/data/e8_stage_ed25519 /mnt/data/e8_stage_ed25519.pub && ssh-keygen -q -t ed25519 -N '' -f /mnt/data/e8_stage_ed25519 && cat /mnt/data/e8_stage_ed25519.pub")"
  if [[ -z "${pub}" ]]; then
    echo "STAGE_FAILED master did not return a stage public key" >&2
    return 1
  fi
  echo "STAGE_PUBKEY_FROM_MASTER"
  for worker in "${WORKERS[@]}"; do
    run_gcloud compute ssh "${worker}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
      --command="mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && grep -qF '${pub}' ~/.ssh/authorized_keys || echo '${pub}' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
  done
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${ROOT}/revision/infra/e8_stage_push.sh" "e8-m:/mnt/data/e8_stage_push.sh"
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${hosts}" "e8-m:/mnt/data/e8_stage_hosts"
  local status_path
  status_path="$(e8_stage_status_path "${RUN_ID}" "${SEED}" "${PHASE}")"
  echo "STAGE_STATUS ${status_path}"
  run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="chmod 600 /mnt/data/e8_stage_ed25519 && nohup bash /mnt/data/e8_stage_push.sh ${remote_root} ${status_path} > /mnt/data/logs/stage.log 2>&1 & echo STAGE_STARTED"
  local deadline pause out rc
  deadline=$((SECONDS + ${E8_STAGE_TIMEOUT_SEC:-3600}))
  pause="${E8_STAGE_POLL_SLEEP:-2}"
  while (( SECONDS < deadline )); do
    set +e
    out="$(e8_ssh_noretry e8-m "cat ${status_path}")"
    rc=$?
    set -e
    if [[ "${rc}" -eq 0 ]]; then
      printf '%s\n' "${out}"
      if printf '%s\n' "${out}" | grep -q 'STAGE_OK'; then
        break
      fi
      if printf '%s\n' "${out}" | grep -q 'STAGE_FAIL'; then
        echo "STAGE_FAILED ${out}" >&2
        return 1
      fi
    else
      echo "STAGE_POLL_RETRY rc=${rc}" >&2
    fi
    sleep "${pause}"
  done
  if ! printf '%s\n' "${out:-}" | grep -q 'STAGE_OK'; then
    echo "STAGE_TIMEOUT waiting for the master to finish the internal copy" >&2
    return 1
  fi
  if ! run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="shred -u /mnt/data/e8_stage_ed25519 2>/dev/null || rm -f /mnt/data/e8_stage_ed25519; test ! -f /mnt/data/e8_stage_ed25519 && echo STAGE_KEY_REMOVED"; then
    echo "STAGE_FAILED master stage key still present" >&2
    return 1
  fi
  local host
  for host in "${HOSTS[@]}"; do
    echo "VERIFY_MANIFEST ${host} ${remote_root}/manifest.json"
    if ! run_gcloud compute ssh "${host}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
      --command="cd /opt/recon/app && /opt/recon/.venv/bin/python -c \"import json,sys; from spark_recon import verify_manifest; p=sys.argv[1]; verify_manifest(p, json.load(open(p+'/manifest.json')))\" ${remote_root}"; then
      echo "VERIFY_MANIFEST_FAILED ${host}" >&2
      return 1
    fi
  done
}

if [[ "${PHASE}" == "preflight" ]]; then
  SMALL="/mnt/data/parquet/${RUN_ID}/preflight"
  echo "PREFLIGHT generate small fixture on e8-m before any 10M generation"
  run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet --command \
    "cd /opt/recon/app && /opt/recon/.venv/bin/python spark_recon.py --phase generate --cdc memory --e2-script --workload fixture --n 2000 --dests 2 --seed ${SEED} --sessions 2 --parquet-root ${SMALL} --run-id ${RUN_ID}-pre"
  stage_from_master "${SMALL}"
  echo "PREFLIGHT resolve hostnames on the four workers, then require each to read Parquet"
  names=()
  host_file="${DEST}/hostnames.txt"
  : > "${host_file}"
  for worker in "${WORKERS[@]}"; do
    echo "HOSTNAME ${worker}"
    got="$(run_gcloud compute ssh "${worker}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
      --command="python3 -c 'import socket; print(socket.gethostname())'")"
    # First line only. Do not pipe through head: pipefail turns a short read into exit 141.
    IFS= read -r got <<< "${got}"
    got="${got//[[:space:]]/}"
    if [[ -z "${got}" ]]; then
      echo "empty hostname for ${worker}" >&2
      exit 1
    fi
    printf '%s %s\n' "${worker}" "${got}" | tee -a "${host_file}"
    names+=("${got}")
  done
  run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="mkdir -p /mnt/data/logs"
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${host_file}" "e8-m:/mnt/data/logs/${RUN_ID}-hostnames.txt"
  # The launcher replaces only live_executors. spark_recon.py is a separate
  # hashed file; its code_sha256 is whatever that file currently hashes to.
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${ROOT}/revision/infra/e8_preflight_launch.py" "e8-m:/opt/recon/app/e8_preflight_launch.py"
  joined="$(IFS=,; echo "${names[*]}")"
  echo "EXPECT_HOSTS ${joined}"
  # SPARK_MASTER is the cluster master on e8-m. The frozen driver reads that env.
  # tee keeps a copy on the VM so the exit trap can collect it before delete.
  pre_cmd="set -o pipefail; mkdir -p /mnt/data/logs; set -a; . /opt/recon/spark_runtime.env; set +a; export SPARK_EXECUTOR_MEMORY=2g SPARK_DRIVER_MEMORY=2g; cd /opt/recon/app && /opt/recon/.venv/bin/python e8_preflight_launch.py --phase preflight --read-existing --executors 4 --worker-timeout 180 --expect-hosts ${joined} --workload fixture --n 2000 --dests 2 --seed ${SEED} --sessions 2 --parquet-root ${SMALL} --run-id ${RUN_ID}-preflight 2>&1 | tee /mnt/data/logs/${RUN_ID}-preflight.log"
  set +e
  pre_out="$(run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet --command="${pre_cmd}")"
  pre_rc=$?
  set -e
  printf '%s\n' "${pre_out}" | tee "${DEST}/preflight.log"
  if [[ "${pre_rc}" -ne 0 ]] || ! printf '%s\n' "${pre_out}" | grep -q 'PREFLIGHT_OK'; then
    echo "PREFLIGHT_FAILED rc=${pre_rc}" >&2
    exit 1
  fi
  for got in "${names[@]}"; do
    if ! printf '%s\n' "${pre_out}" | grep -q "${got}"; then
      echo "preflight output missing host ${got}" >&2
      exit 1
    fi
  done
  echo "PREFLIGHT_PASS ${joined}"
  exit 0
fi

REMOTE_ROOT="/mnt/data/parquet/${RUN_ID}/seed${SEED}"
OUT="/mnt/data/results/${RUN_ID}"
LOG="/mnt/data/logs/${RUN_ID}_seed${SEED}.driver.log"
STATUS="/mnt/data/results/${RUN_ID}/STATUS.json"

# Timed heaps are 20g/12g via spark_timed_env.sh, which sources the same
# spark_runtime.env the preflight uses. Page cache is dropped on every host
# before each arm by E8_CACHE_DROP_HOOK, not by one laptop pass.
install_cache_key() {
  local pub ip hosts
  pub="$(run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="rm -f /opt/recon/cache_ed25519 /opt/recon/cache_ed25519.pub && ssh-keygen -q -t ed25519 -N '' -f /opt/recon/cache_ed25519 && cat /opt/recon/cache_ed25519.pub")"
  if [[ -z "${pub}" ]]; then
    echo "CACHE_KEY_FAILED" >&2
    return 1
  fi
  for worker in "${WORKERS[@]}"; do
    run_gcloud compute ssh "${worker}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
      --command="mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && grep -qF '${pub}' ~/.ssh/authorized_keys || echo '${pub}' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
  done
  hosts="${DEST}/e8_cache_hosts"
  : > "${hosts}"
  ip="$(e8_host_field e8-m 3)"
  printf 'e8-m %s\n' "${ip}" >> "${hosts}"
  for worker in "${WORKERS[@]}"; do
    ip="$(e8_host_field "${worker}" 3)"
    printf '%s %s\n' "${worker}" "${ip}" >> "${hosts}"
  done
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${ROOT}/revision/infra/e8_drop_caches.sh" "e8-m:/opt/recon/e8_drop_caches.sh"
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${hosts}" "e8-m:/opt/recon/e8_cache_hosts"
  run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="chmod 700 /opt/recon/e8_drop_caches.sh /opt/recon/cache_ed25519"
}
install_cache_key
run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
  "${ROOT}/revision/infra/e8_require_spark_env.sh" "e8-m:/opt/recon/e8_require_spark_env.sh"
run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
  --command="chmod 755 /opt/recon/e8_require_spark_env.sh"
case "${E8_BENCH_WORKLOAD:-}" in
  medium|large) ;;
  *)
    echo "E8_BENCH_WORKLOAD must be medium or large. There is no default." >&2
    exit 1
    ;;
esac
BENCH_RESOLVED="$(cd "${ROOT}" && PYTHONPATH="${ROOT}" "${ROOT}/.venv311/bin/python" -c 'import sys; from run_perf import WORKLOADS; n,d=WORKLOADS[sys.argv[1]]; print("workload=%s n=%s dests=%s systems=%s" % (sys.argv[1], n, d, d+1))' "${E8_BENCH_WORKLOAD}")"
echo "BENCH_RESOLVED ${BENCH_RESOLVED}"
read -r BENCH_N BENCH_DESTS < <(cd "${ROOT}" && PYTHONPATH="${ROOT}" "${ROOT}/.venv311/bin/python" -c 'import sys; from run_perf import WORKLOADS; n,d=WORKLOADS[sys.argv[1]]; print(n, d)' "${E8_BENCH_WORKLOAD}")
REMOTE_SH="${DEST}/remote_run.sh"
cat > "${REMOTE_SH}" <<EOF
#!/bin/bash
set -euo pipefail
ec=0
mkdir -p ${OUT} /mnt/data/logs
/opt/recon/e8_require_spark_env.sh /opt/recon/spark_runtime.env "\$(cat /opt/recon/MASTER_IP)"
set -a
# shellcheck disable=SC1091
. /opt/recon/spark_timed_env.sh
set +a
: "\${SPARK_MASTER:?SPARK_MASTER unset after spark_timed_env.sh}"
: "\${SPARK_DRIVER_HOST:?SPARK_DRIVER_HOST unset after spark_timed_env.sh}"
: "\${PYSPARK_PYTHON:?PYSPARK_PYTHON unset after spark_timed_env.sh}"
: "\${RECON_PYTHON:?RECON_PYTHON unset after spark_timed_env.sh}"
: "\${E8_EXECUTOR_HOSTS:?E8_EXECUTOR_HOSTS unset after spark_timed_env.sh}"
cd /opt/recon/app
/opt/recon/.venv/bin/python spark_recon.py --phase generate --cdc kafka --e2-script \\
  --workload ${E8_BENCH_WORKLOAD} --seed ${SEED} --sessions 2 \\
  --parquet-root ${REMOTE_ROOT} --run-id ${RUN_ID} || ec=\$?
if [[ "\${ec}" -eq 0 ]]; then
  staged=0
  for _ in \$(seq 1 3600); do
    if [[ -f ${OUT}/STAGED ]]; then staged=1; break; fi
    sleep 1
  done
  if [[ "\${staged}" -ne 1 ]]; then
    echo "STAGED flag missing; not starting the timed run" >&2
    ec=1
  fi
fi
if [[ "\${ec}" -eq 0 ]]; then
  /opt/recon/.venv/bin/python spark_recon.py --phase run --read-existing --cdc kafka --e2-script \\
    --workload ${E8_BENCH_WORKLOAD} --seed ${SEED} --sessions 2 --executors 4 --systems ${ARMS} \\
    --parquet-root ${REMOTE_ROOT} --run-id ${RUN_ID} --out-dir ${OUT} || ec=\$?
fi
# The frozen completion writer does not know the launcher. Stamp the hash
# beside code_sha256 after the writer finishes. This does not load Spark
# and does not replace live_executors.
/opt/recon/.venv/bin/python /opt/recon/app/e8_preflight_launch.py --stamp-completion \
  ${OUT}/e8_${RUN_ID}_seed${SEED}.completion.json || echo STAMP_SKIPPED
python3 -c 'import json,os,sys; p=sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True); json.dump({"status": "PASSED" if int(sys.argv[2])==0 else "FAILED", "stage": "run", "exit_code": int(sys.argv[2])}, open(p,"w"))' ${STATUS} "\${ec}"
exit "\${ec}"
EOF
run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
  "${REMOTE_SH}" "e8-m:/mnt/data/run_${RUN_ID}.sh"
echo "LAUNCH detached generate+run on e8-m. Poll starts at launch, not after the job returns."
LAUNCH_AT="${SECONDS}"
run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet --command \
  "nohup bash /mnt/data/run_${RUN_ID}.sh > ${LOG} 2>&1 &"
deadline=$((LAUNCH_AT + POLL_TIMEOUT))
status="TIMEOUT"
staged=0
while (( SECONDS < deadline )); do
  if [[ "${staged}" -eq 0 ]]; then
    if run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
      --command="test -f ${REMOTE_ROOT}/manifest.json"; then
      stage_from_master "${REMOTE_ROOT}"
      run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet \
        --command="touch ${OUT}/STAGED"
      staged=1
    fi
  fi
  if polled="$(run_gcloud compute ssh e8-m --project="${PROJECT}" --zone="${ZONE}" --quiet --command="cat ${STATUS}")"; then
    printf '%s\n' "${polled}"
    if printf '%s\n' "${polled}" | grep -q 'PASSED'; then
      status="PASSED"
      break
    fi
    if printf '%s\n' "${polled}" | grep -q 'FAILED'; then
      status="FAILED"
      break
    fi
  fi
  sleep 0.2
done
echo "POLL ${status} elapsed=$((SECONDS - LAUNCH_AT))s bound=${POLL_TIMEOUT}s"
if [[ "${status}" != "PASSED" ]]; then
  echo "remote job ${status}; pipeline teardown follows" >&2
  exit 1
fi
bash "$(cd "$(dirname "$0")" && pwd)/e8_copy_results.sh" e8-m "${OUT}" "${DEST}/results"
run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
  "e8-m:${LOG}" "${DEST}/"
if [[ "${E8_DRY_RUN:-}" != "1" ]]; then
  (cd "${ROOT}" && PYTHONPATH="${ROOT}" "${ROOT}/.venv311/bin/python" revision/infra/e8_require_pilot.py \
    "${DEST}/results/${RUN_ID}/e8_${RUN_ID}_seed${SEED}.completion.json" "${RUN_ID}" \
    --timed-run --seed "${SEED}" --workload "${E8_BENCH_WORKLOAD}" \
    --n "${BENCH_N}" --n-dests "${BENCH_DESTS}")
fi
echo "Copied to ${DEST}."
