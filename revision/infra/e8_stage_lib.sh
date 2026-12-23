#!/bin/bash
# Stage status is per run, seed, and phase. A preflight STAGE_OK must not
# satisfy the benchmark wait.
e8_stage_status_path() {
  local run_id="$1" seed="$2" phase="$3"
  printf '/mnt/data/stage.status.%s.seed%s.%s\n' "${run_id}" "${seed}" "${phase}"
}

# Read one status file. E8_STATUS_READ overrides the remote cat for tests.
e8_read_status() {
  local path="$1"
  if [[ -n "${E8_STATUS_READ:-}" ]]; then
    "${E8_STATUS_READ}" "${path}"
    return
  fi
  e8_ssh_noretry e8-m "cat ${path}"
}

# Returns 0 only when THIS path contains STAGE_OK. A different file is ignored.
e8_wait_own_status() {
  local path="$1"
  local tries="${2:-5}"
  local i=0 text
  while (( i < tries )); do
    set +e
    text="$("${E8_STATUS_READ:-e8_read_status}" "${path}" 2>/dev/null)"
    set -e
    if [[ "${text}" == *"STAGE_FAIL"* ]]; then
      echo "STAGE_FAILED ${text}" >&2
      return 1
    fi
    if [[ "${text}" == *"STAGE_OK"* ]]; then
      printf '%s\n' "${text}"
      return 0
    fi
    echo "STAGE_WAITING ${path}" >&2
    i=$((i + 1))
  done
  echo "STAGE_TIMEOUT ${path}" >&2
  return 1
}
