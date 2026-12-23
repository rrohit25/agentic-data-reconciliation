#!/bin/bash
# Remote (or locally simulated) step wrapper.
# The EXIT trap is the last writer of the one status file the laptop waits on.
# It runs even when generation, staging, scan-check, or the benchmark exits early.
set -u

STATUS="${E8_STATUS:?status path}"
LOG="${E8_LOG:?log path}"
STAGE="${E8_STAGE:-start}"
RC=0

# Invoked by the EXIT trap below.
# shellcheck disable=SC2329
publish() {
  local ec=$?
  if [[ "${ec}" -ne 0 ]]; then
    RC="${ec}"
  fi
  local result="FAILED"
  if [[ "${RC}" -eq 0 ]]; then
    result="PASSED"
  fi
  mkdir -p "$(dirname "${STATUS}")" "$(dirname "${LOG}")"
  echo "wrapper_exit stage=${STAGE} rc=${RC}" >> "${LOG}"
  python3 - "${STATUS}" "${LOG}" "${result}" "${STAGE}" "${RC}" <<'PY'
import hashlib, json, os, sys
status_path, log_path, result, stage, rc = sys.argv[1:]

def sha(path):
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

doc = {
    "status": result,
    "stage": stage,
    "exit_code": int(rc),
    "log": os.path.abspath(log_path),
    "log_sha256": sha(log_path),
}
tmp = status_path + ".tmp"
with open(tmp, "w", encoding="utf-8") as handle:
    json.dump(doc, handle, indent=1)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
os.replace(tmp, status_path)
print("STATUS", result, stage, rc)
PY
  exit "${RC}"
}
trap publish EXIT

mkdir -p "$(dirname "${STATUS}")" "$(dirname "${LOG}")"
touch "${LOG}"

if [[ -n "${E8_SIMULATE:-}" ]]; then
  echo "simulate ${E8_SIMULATE}" >> "${LOG}"
  case "${E8_SIMULATE}" in
    staging) STAGE=staging; exit 4 ;;
    scan) STAGE=scan-check; exit 5 ;;
    crash) STAGE=run; exit 6 ;;
    success) STAGE=run; echo benchmark-ok >> "${LOG}"; exit 0 ;;
    *) echo "unknown simulate ${E8_SIMULATE}" >> "${LOG}"; STAGE=simulate; exit 9 ;;
  esac
fi

if [[ -n "${E8_STEPS:-}" ]]; then
  STAGE="${E8_STAGE:-steps}"
  bash "${E8_STEPS}"
  exit $?
fi
exit 0
