#!/bin/bash
# Local stand-in for the remote wrapper. No gcloud.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
BASE="${ROOT}/runs/status_tests"
rm -rf "${BASE}"
mkdir -p "${BASE}"

run_case() {
  local name="$1"
  local sim="$2"
  local expect="$3"
  local dir="${BASE}/${name}"
  mkdir -p "${dir}"
  set +e
  E8_SIMULATE="${sim}" E8_STATUS="${dir}/STATUS.json" E8_LOG="${dir}/wrapper.log" \
    bash "${ROOT}/e8_remote_wrapper.sh"
  local wrap_rc=$?
  E8_LOG="${dir}/wrapper.log" bash "${ROOT}/e8_poll_status.sh" "${dir}/STATUS.json" 5 "${dir}"
  local poll_rc=$?
  set -e
  python3 - "${dir}/STATUS.json" "${name}" "${expect}" "${poll_rc}" "${wrap_rc}" <<'PY'
import json, os, sys
path, name, expect, poll_rc, wrap_rc = sys.argv[1:]
doc = json.load(open(path, encoding="utf-8"))
log = doc["log"]
assert os.path.isfile(log), name + " log missing"
assert doc["log_sha256"], name + " log hash missing"
assert doc["status"] == expect, (name, doc["status"], expect)
assert int(poll_rc) == (0 if expect == "PASSED" else 2), (name, poll_rc)
print("CASE", name, doc["status"], doc["stage"], "poll", poll_rc, "wrap", wrap_rc, "log_ok")
PY
}

run_case staging staging FAILED
run_case scan scan FAILED
run_case crash crash FAILED
run_case success success PASSED

# A Python completion alone must not satisfy the poller.
mkdir -p "${BASE}/timeout"
echo '{"status":"PASSED"}' > "${BASE}/timeout/completion.json"
set +e
bash "${ROOT}/e8_poll_status.sh" "${BASE}/timeout/STATUS.json" 1 "${BASE}/timeout"
timeout_rc=$?
set -e
if [[ "${timeout_rc}" -ne 3 ]]; then
  echo "timeout case returned ${timeout_rc}, want 3" >&2
  exit 1
fi
echo "CASE timeout poll 3 (completion json ignored)"
echo "STATUS_TESTS_OK"
