#!/bin/bash
# up, deploy, preflight, and (unless E8_MODE=preflight) generate/run.
# EXIT, INT, and TERM all reach teardown after a best-effort log copy.
# E8_MODE=preflight stops after PREFLIGHT_PASS and does not start the 10M benchmark.
# The $150 budget is an alert only. $2.20/h is an estimate.
set -euo pipefail

if [[ "${E8_DRY_RUN:-}" != "1" && "${E8_DRAFT_EXECUTE:-}" != "I_HAVE_READ_THE_SPEC" ]]; then
  echo "Draft only." >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")" && pwd)"
export E8_RUN_ID="${E8_RUN_ID:-e8pipeline}"
SEED="${1:-7}"
export E8_RUN_DIR="${E8_RUN_DIR:-${ROOT}/../runs/${E8_RUN_ID}}"
MODE="${E8_MODE:-full}"
case "${MODE}" in
  full|preflight) ;;
  *)
    echo "E8_MODE must be full or preflight (got ${MODE})" >&2
    exit 2
    ;;
esac
mkdir -p "${E8_RUN_DIR}"
if [[ -e "${E8_RUN_DIR}/teardown.armed" || -e "${E8_RUN_DIR}/resources.journal" ]]; then
  echo "Run directory contains an existing resource journal. Use a fresh run directory." >&2
  exit 1
fi
echo "E8_MODE ${MODE}"

# gcloud's default interpreter is a Python 3.14 venv. Python 3.14 removed
# ssl.PROTOCOL_TLSv1, and gcloud's vendored urllib3 still references it, so
# `gcloud storage` crashes on import. Homebrew Python 3.13 still has the name.
export CLOUDSDK_PYTHON="/opt/homebrew/bin/python3.13"
if [[ ! -x "${CLOUDSDK_PYTHON}" ]]; then
  echo "CLOUDSDK_PYTHON is not executable: ${CLOUDSDK_PYTHON}" >&2
  exit 1
fi
storage_err="${E8_RUN_DIR}/gcloud_storage_load.err"
if ! gcloud storage --help >/dev/null 2>"${storage_err}"; then
  echo "gcloud storage failed to load with CLOUDSDK_PYTHON=${CLOUDSDK_PYTHON}" >&2
  cat "${storage_err}" >&2
  exit 1
fi
echo "GCLOUD_STORAGE_OK ${CLOUDSDK_PYTHON}"

teardown_done=0
gcloud_cmd() {
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    # shellcheck disable=SC2086
    ${E8_GCLOUD} "$@"
  else
    gcloud "$@"
  fi
}

on_exit() {
  local ec=$?
  # A second Ctrl-C must not abort the copy or the deletes.
  trap '' INT TERM
  if [[ "${teardown_done}" -eq 1 ]]; then
    exit "${ec}"
  fi
  teardown_done=1
  echo "COLLECT logs then teardown (pipeline exit ${ec}, mode ${MODE})"
  set +e
  local copy_rc=0
  local log_rc=0
  if [[ ! -f "${E8_RUN_DIR}/teardown.armed" ]]; then
    echo "COLLECT_SKIPPED ${E8_RUN_ID} created nothing"
  elif [[ "${MODE}" == "preflight" ]]; then
    # Preflight-only has no benchmark results directory and no timed driver log.
    # A missing benchmark artifact must not fail this collect and must not skip teardown.
    echo "COLLECT preflight log and per-worker hostnames"
    gcloud_cmd compute scp --project=YOUR_GCP_PROJECT_ID --zone=us-central1-a \
      "e8-m:/mnt/data/logs/${E8_RUN_ID}-preflight.log" "${E8_RUN_DIR}/preflight_remote.log"
    copy_rc=$?
    gcloud_cmd compute scp --project=YOUR_GCP_PROJECT_ID --zone=us-central1-a \
      "e8-m:/mnt/data/logs/${E8_RUN_ID}-hostnames.txt" "${E8_RUN_DIR}/hostnames_remote.txt"
    log_rc=$?
    if [[ "${copy_rc}" -ne 0 ]]; then
      echo "PREFLIGHT_LOG_COPY_FAILED rc=${copy_rc}" >&2
    fi
    if [[ "${log_rc}" -ne 0 ]]; then
      echo "HOSTNAME_COPY_FAILED rc=${log_rc}" >&2
    fi
    # The run already wrote local copies. A remote miss after that is recorded
    # and does not by itself fail a preflight that passed.
    if [[ "${ec}" -eq 0 && "${copy_rc}" -ne 0 && ! -s "${E8_RUN_DIR}/preflight.log" ]]; then
      ec=1
    fi
    if [[ "${ec}" -eq 0 && "${log_rc}" -ne 0 && ! -s "${E8_RUN_DIR}/hostnames.txt" ]]; then
      ec=1
    fi
    copy_rc=0
    log_rc=0
  else
    bash "${ROOT}/e8_copy_results.sh" e8-m "/mnt/data/results/${E8_RUN_ID}" "${E8_RUN_DIR}/results"
    copy_rc=$?
    gcloud_cmd compute scp --project=YOUR_GCP_PROJECT_ID --zone=us-central1-a \
      "e8-m:/mnt/data/logs/${E8_RUN_ID}_seed${SEED}.driver.log" "${E8_RUN_DIR}/"
    log_rc=$?
    if [[ "${copy_rc}" -ne 0 || "${log_rc}" -ne 0 ]]; then
      echo "LOG_COPY_FAILED results=${copy_rc} log=${log_rc}" >&2
    fi
  fi
  local down_rc=0
  if [[ ! -f "${E8_RUN_DIR}/teardown.armed" ]]; then
    echo "TEARDOWN_NOT_ARMED ${E8_RUN_ID} created nothing; no delete calls"
  else
    bash "${ROOT}/e8_down_draft.sh" "${E8_RUN_ID}" "${SEED}" || down_rc=$?
  fi
  if [[ "${down_rc}" -ne 0 ]]; then
    echo "TEARDOWN_FAILED rc=${down_rc}" >&2
    if [[ "${ec}" -eq 0 ]]; then
      ec="${down_rc}"
    fi
  fi
  if [[ "${copy_rc}" -ne 0 || "${log_rc}" -ne 0 ]]; then
    if [[ "${ec}" -eq 0 ]]; then
      ec=1
    fi
  fi
  exit "${ec}"
}
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "=== 0 bundle gate (before any VM) ==="
bash "${ROOT}/e8_bundle_gate.sh"
if [[ "${MODE}" == "full" ]]; then
  echo "=== 0b full-residue fixture (before any 10M VM) ==="
  bash "${ROOT}/e8_residue_gate.sh"
fi
if [[ "${MODE}" == "preflight" ]]; then
  # 75 minutes covers create, install, internal staging, and the read.
  # 3h remains the ceiling for a later full run; that budget is not invented here.
  export E8_MAX_RUN_DURATION=75m
  echo "MAX_RUN_DURATION 75m (preflight; ceiling for a full run is 3h)"
fi
echo "=== 1 up ==="
bash "${ROOT}/e8_up_draft.sh"
echo "=== 2 deploy ==="
bash "${ROOT}/e8_deploy_draft.sh"
echo "=== 3 preflight (small fixture, before any 10M generate) ==="
E8_PHASE=preflight bash "${ROOT}/e8_run_draft.sh" "${SEED}"
if [[ "${MODE}" == "preflight" ]]; then
  echo "PREFLIGHT_ONLY stop after PREFLIGHT_PASS. The 10M benchmark will not start."
  echo "=== pipeline steps finished; teardown runs from the exit trap ==="
  exit 0
fi
echo "=== 4 generate, stage, run ==="
E8_PHASE=benchmark bash "${ROOT}/e8_run_draft.sh" "${SEED}"
echo "=== 5 collect is inside the benchmark poll and the exit trap ==="
echo "=== pipeline steps finished; teardown runs from the exit trap ==="
