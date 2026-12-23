#!/bin/bash
# A stale preflight STAGE_OK must not finish the benchmark wait.
# The benchmark file appears only on the third read.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=e8_stage_lib.sh
source "${ROOT}/e8_stage_lib.sh"

pre="$(e8_stage_status_path e8demo 7 preflight)"
ben="$(e8_stage_status_path e8demo 7 benchmark)"
if [[ "${pre}" == "${ben}" || "${ben}" == "/mnt/data/stage.status" ]]; then
  echo "STAGE_STATUS_FAIL paths are not distinct" >&2
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
echo STAGE_OK > "${work}/stage.status"
state="${work}/reads"
: > "${state}"

read_status() {
  local path="$1"
  if [[ "${path}" == "/mnt/data/stage.status" || "${path}" == "${pre}" ]]; then
    echo "STAGE_STATUS_FAIL read the stale file ${path}" >&2
    exit 1
  fi
  if [[ "${path}" != "${ben}" ]]; then
    echo "STAGE_STATUS_FAIL unexpected path ${path}" >&2
    exit 1
  fi
  local n=0
  if [[ -f "${state}" ]]; then
    n="$(wc -l < "${state}" | tr -d ' ')"
  fi
  echo "$n" >> "${state}"
  if [[ "${n}" -lt 2 ]]; then
    return 1
  fi
  printf 'STAGE_OK\n'
}

export E8_STATUS_READ=read_status
# The library calls E8_STATUS_READ when set inside e8_read_status, but
# e8_wait_own_status calls E8_STATUS_READ directly when that variable is set.
out="$(e8_wait_own_status "${ben}" 5)"
reads="$(wc -l < "${state}" | tr -d ' ')"
if [[ "${out}" != "STAGE_OK" || "${reads}" -ne 3 ]]; then
  echo "STAGE_STATUS_FAIL out=${out} reads=${reads}" >&2
  exit 1
fi
echo "STAGE_STATUS_OK waited ${reads} reads for ${ben}"
