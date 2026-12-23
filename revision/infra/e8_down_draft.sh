#!/bin/bash
# Idempotent teardown by name. Further INT/TERM are ignored so a second
# Ctrl-C cannot stop the deletes. A failed list is LEFTOVER_UNKNOWN, not a skip.
# The $150 budget is an alert only. $2.20/h is an estimate.
set -euo pipefail
trap '' INT TERM

if [[ "${E8_DRY_RUN:-}" != "1" && "${E8_DRAFT_EXECUTE:-}" != "I_HAVE_READ_THE_SPEC" ]]; then
  echo "Draft only. Refusing to delete resources." >&2
  exit 1
fi

run_gcloud() {
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    # shellcheck disable=SC2086
    ${E8_GCLOUD} "$@"
  else
    gcloud "$@"
  fi
}

is_network_error() {
  local text="$1"
  [[ "${text}" == *"Failed to resolve"* || "${text}" == *"NameResolutionError"* || "${text}" == *"Could not resolve"* || "${text}" == *"nodename nor servname"* || "${text}" == *"Broken pipe"* || "${text}" == *"Connection reset"* || "${text}" == *"Network is unreachable"* ]]
}

# DNS and link errors are retried until E8_TEARDOWN_WAIT_SEC (default 30 min).
# A missing resource is already gone. Any other error is tried once more, then returned.
call_with_network_retry() {
  local kind="$1"
  shift
  local wait_sec="${E8_TEARDOWN_WAIT_SEC:-1800}"
  local pause="${E8_TEARDOWN_BACKOFF_SEC:-2}"
  local deadline=$((SECONDS + wait_sec))
  local out err rc plain=0 errfile
  while true; do
    errfile="$(mktemp)"
    set +e
    out="$("$@" 2>"${errfile}")"
    rc=$?
    set -e
    err="$(cat "${errfile}" 2>/dev/null || true)"
    rm -f "${errfile}"
    if [[ -n "${err}" ]]; then
      printf '%s\n' "${err}" >&2
    fi
    if [[ "${rc}" -eq 0 ]]; then
      printf '%s\n' "${out}"
      return 0
    fi
    if [[ "${err}" == *"was not found"* || "${err}" == *"NOT_FOUND"* ]]; then
      echo "DELETE_ABSENT ${kind}" >&2
      return 0
    fi
    if is_network_error "${err}" && (( SECONDS < deadline )); then
      echo "DNS_RETRY ${kind}" >&2
      sleep "${pause}"
      if [[ "${pause}" -lt 30 ]]; then
        pause=$((pause * 2))
        if [[ "${pause}" -gt 30 ]]; then
          pause=30
        fi
      fi
      continue
    fi
    if [[ "${plain}" -eq 0 ]]; then
      plain=1
      echo "DELETE_RETRY ${kind}" >&2
      continue
    fi
    if [[ -n "${out}" ]]; then
      printf '%s\n' "${out}" >&2
    fi
    echo "DELETE_FAILED ${kind} rc=${rc}" >&2
    return "${rc}"
  done
}

retry_delete() {
  local kind="$1"
  shift
  call_with_network_retry "${kind}" run_gcloud "$@" || echo "DELETE_GAVE_UP ${kind}" >&2
  return 0
}

PROJECT=YOUR_GCP_PROJECT_ID
ZONE=us-central1-a
RUN_ID="${1:?run_id}"
SEED="${2:?seed}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOCAL="${E8_RUN_DIR:-${ROOT}/revision/infra/runs/${RUN_ID}}"
mkdir -p "${LOCAL}"

echo "TEARDOWN ${RUN_ID} seed ${SEED} (further INT/TERM ignored)"
RUN_LABEL="$(printf '%s' "${RUN_ID}" | tr '[:upper:]_' '[:lower:]-')"
ARMED=0
if [[ -f "${LOCAL}/teardown.armed" && -s "${LOCAL}/resources.journal" ]]; then
  ARMED=1
else
  echo "TEARDOWN_NOT_ARMED ${RUN_ID} created nothing; no delete calls"
fi

# Instances first. Data disks are attached with auto-delete, so deleting a
# disk while its instance still exists fails with "already being used".
# After the instance is gone the disk delete either removes a leftover or
# reports the disk was already removed.
delete_journal() {
  local want kind name
  for want in instances disks buckets; do
    while read -r kind name; do
      [[ -n "${kind}" && -n "${name}" && "${kind}" == "${want}" ]] || continue
      delete_if_ours "${kind}" "${name}"
    done < "${LOCAL}/resources.journal"
  done
}

delete_if_ours() {
  local kind="$1" name="$2" label="" errfile err rc
  if [[ "${ARMED}" -ne 1 ]]; then
    return 0
  fi
  if ! grep -qx "${kind} ${name}" "${LOCAL}/resources.journal"; then
    echo "DELETE_NOT_OURS ${kind} ${name} not in journal" >&2
    return 0
  fi
  errfile="$(mktemp)"
  set +e
  case "${kind}" in
    instances|disks)
      label="$(run_gcloud compute "${kind}" describe "${name}" --project="${PROJECT}" --zone="${ZONE}" --format='value(labels.e8-run-id)' 2>"${errfile}")"
      ;;
    buckets)
      label="$(run_gcloud storage buckets describe "${name}" --format='value(labels.e8-run-id)' 2>"${errfile}")"
      ;;
    *)
      rm -f "${errfile}"
      echo "DELETE_NOT_OURS ${kind} ${name} unknown kind" >&2
      return 0
      ;;
  esac
  rc=$?
  set -e
  err="$(cat "${errfile}" 2>/dev/null || true)"
  rm -f "${errfile}"
  if [[ "${rc}" -ne 0 ]]; then
    if [[ "${err}" == *"was not found"* || "${err}" == *"NOT_FOUND"* ]]; then
      echo "DELETE_ABSENT ${kind} ${name}" >&2
      return 0
    fi
    if [[ -n "${err}" ]]; then
      printf '%s\n' "${err}" >&2
    fi
    echo "DELETE_DESCRIBE_FAILED ${kind} ${name} rc=${rc}" >&2
    return 0
  fi
  label="${label%%$'\n'*}"
  # A bucket we just created may have no label if `buckets update --update-labels`
  # failed. It is still ours because the journal was written at create time.
  # A different label is someone else's bucket and is not deleted.
  if [[ "${kind}" == "buckets" && -z "${label}" ]]; then
    echo "DELETE_UNLABELED_OURS ${name}" >&2
  elif [[ "${label}" != "${RUN_LABEL}" ]]; then
    echo "DELETE_NOT_OURS ${kind} ${name} label=${label:-empty} want=${RUN_LABEL}" >&2
    return 0
  fi
  case "${kind}" in
    instances) retry_delete "instance ${name}" compute instances delete "${name}" --project="${PROJECT}" --zone="${ZONE}" --quiet ;;
    disks) retry_delete "disk ${name}" compute disks delete "${name}" --project="${PROJECT}" --zone="${ZONE}" --quiet ;;
    buckets) retry_delete "bucket ${name}" storage rm -r "${name}" ;;
  esac
}

if [[ "${ARMED}" -eq 1 ]]; then
  delete_journal
fi

list_section() {
  local title="$1"
  shift
  local out rc
  echo "=== ${title} ==="
  set +e
  out="$(call_with_network_retry "${title}" "$@")"
  rc=$?
  set -e
  printf '%s\n' "${out}"
  if [[ "${rc}" -ne 0 ]]; then
    echo "LEFTOVER_UNKNOWN ${title} list failed rc=${rc}" >&2
    return 1
  fi
  return 0
}

# gcloud storage ls exits non-zero when the project has no buckets
# ("matched no objects"). That is an empty listing, not an auth failure.
list_buckets() {
  local out err rc errfile
  errfile="$(mktemp)"
  set +e
  out="$(run_gcloud storage ls --project="${PROJECT}" 2>"${errfile}")"
  rc=$?
  set -e
  err="$(cat "${errfile}" 2>/dev/null || true)"
  rm -f "${errfile}"
  if [[ -n "${err}" ]]; then
    printf '%s\n' "${err}" >&2
  fi
  if [[ "${rc}" -ne 0 && "${err}" == *"matched no objects"* ]]; then
    printf 'NO_BUCKETS\n'
    return 0
  fi
  printf '%s\n' "${out}"
  return "${rc}"
}

LISTING="${LOCAL}/teardown_listing.txt"
unknown=0
{
  list_section instances run_gcloud compute instances list --project="${PROJECT}" || unknown=1
  list_section disks run_gcloud compute disks list --project="${PROJECT}" || unknown=1
  list_section addresses run_gcloud compute addresses list --project="${PROJECT}" || unknown=1
  list_section buckets list_buckets || unknown=1
  list_section firewall run_gcloud compute firewall-rules list --project="${PROJECT}" || unknown=1
} > "${LISTING}"

if [[ "${unknown}" -ne 0 ]]; then
  echo "LEFTOVER_UNKNOWN one or more list calls failed. See ${LISTING}" >&2
  exit 1
fi

if [[ "${ARMED}" -eq 1 ]] && grep -E 'e8-|af3-e8' "${LISTING}" >/dev/null; then
  echo "TEARDOWN_LEFTOVER journaled names still listed; deleting only this run's resources" >&2
  delete_journal
  unknown=0
  {
    list_section instances run_gcloud compute instances list --project="${PROJECT}" || unknown=1
    list_section disks run_gcloud compute disks list --project="${PROJECT}" || unknown=1
    list_section addresses run_gcloud compute addresses list --project="${PROJECT}" || unknown=1
    list_section buckets list_buckets || unknown=1
    list_section firewall run_gcloud compute firewall-rules list --project="${PROJECT}" || unknown=1
  } > "${LISTING}"
  if [[ "${unknown}" -ne 0 ]]; then
    echo "LEFTOVER_UNKNOWN re-list failed. See ${LISTING}" >&2
    exit 1
  fi
  if grep -E 'e8-|af3-e8' "${LISTING}" >/dev/null; then
    echo "TEARDOWN_LEFTOVER e8 resources remain after a second delete. See ${LISTING}" >&2
    exit 1
  fi
fi
echo "TEARDOWN_CLEAN ${LISTING}"
echo "Budget note: this delete is the script, not the budget alert. \$2.20/h was an estimate."
