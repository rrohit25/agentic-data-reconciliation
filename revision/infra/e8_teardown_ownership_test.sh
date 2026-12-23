#!/bin/bash
# A refused launch must not delete resources another run owns.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SHIM="${ROOT}/e8_gcloud_shim.sh"

# Direct teardown with no journal: zero delete invocations.
d1="$(mktemp -d)"
log1="${d1}/gcloud.log"
E8_DRY_RUN=1 E8_GCLOUD="${SHIM}" E8_GCLOUD_LOG="${log1}" E8_SHIM_MODE=success \
  E8_RUN_DIR="${d1}" E8_RUN_ID=notarmed \
  bash "${ROOT}/e8_down_draft.sh" notarmed 7 >"${d1}/out" 2>&1
if grep -q ' delete ' "${log1}"; then
  echo "TEARDOWN_TEST_FAIL unarmed down issued a delete" >&2
  exit 1
fi
if ! grep -q 'TEARDOWN_NOT_ARMED' "${d1}/out"; then
  echo "TEARDOWN_TEST_FAIL missing TEARDOWN_NOT_ARMED" >&2
  exit 1
fi
echo "PASS unarmed teardown makes no delete calls"

# Journal names this run, but the live label belongs to someone else.
d2="$(mktemp -d)"
log2="${d2}/gcloud.log"
touch "${d2}/teardown.armed"
printf 'instances e8-m\ndisks e8-m-data\n' > "${d2}/resources.journal"
E8_DRY_RUN=1 E8_GCLOUD="${SHIM}" E8_GCLOUD_LOG="${log2}" E8_SHIM_MODE=foreign_label \
  E8_RUN_DIR="${d2}" E8_RUN_ID=thisrun \
  bash "${ROOT}/e8_down_draft.sh" thisrun 7 >"${d2}/out" 2>&1
if grep -q ' delete ' "${log2}"; then
  echo "TEARDOWN_TEST_FAIL foreign label was deleted" >&2
  cat "${log2}" >&2
  exit 1
fi
if ! grep -q 'DELETE_NOT_OURS' "${d2}/out"; then
  echo "TEARDOWN_TEST_FAIL did not record DELETE_NOT_OURS" >&2
  exit 1
fi
echo "PASS foreign label is not deleted"

# Pipeline refuse: another run's disk is listed, this run creates nothing.
d3="$(mktemp -d)"
log3="${d3}/gcloud.log"
set +e
E8_DRY_RUN=1 E8_GCLOUD="${SHIM}" E8_GCLOUD_LOG="${log3}" E8_SHIM_MODE=existing_disk \
  E8_RUN_DIR="${d3}" E8_RUN_ID=refused E8_MODE=preflight \
  E8_RETRY_SLEEP=0 E8_STAGE_POLL_SLEEP=0 E8_TEARDOWN_BACKOFF_SEC=0 E8_TEARDOWN_WAIT_SEC=3 \
  bash "${ROOT}/e8_pipeline_draft.sh" 7 >"${d3}/out" 2>&1
rc=$?
set -e
if [[ "${rc}" -eq 0 ]]; then
  echo "TEARDOWN_TEST_FAIL refused launch exited 0" >&2
  exit 1
fi
if grep -q ' delete ' "${log3}"; then
  echo "TEARDOWN_TEST_FAIL refused launch issued a delete" >&2
  grep ' delete ' "${log3}" >&2
  exit 1
fi
if ! grep -q 'TEARDOWN_NOT_ARMED' "${d3}/out"; then
  echo "TEARDOWN_TEST_FAIL pipeline did not skip teardown" >&2
  exit 1
fi
if ! grep -q 'REFUSE_EXISTING' "${d3}/out"; then
  echo "TEARDOWN_TEST_FAIL did not refuse" >&2
  exit 1
fi
echo "PASS refused launch while another disk exists makes zero delete calls"
rm -rf "${d1}" "${d2}" "${d3}"
echo "TEARDOWN_OWNERSHIP_OK"
