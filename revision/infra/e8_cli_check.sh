#!/bin/bash
# One real-CLI pass of the pipeline's own create/label/describe/ssh/delete
# functions. Smallest machine. Distinct names so a leftover cannot be the
# timed run's e8-m. Not a benchmark.
set -euo pipefail
export CLOUDSDK_PYTHON="${CLOUDSDK_PYTHON:-/opt/homebrew/bin/python3.13}"
export E8_DRAFT_EXECUTE=I_HAVE_READ_THE_SPEC
ROOT="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=e8_remote.sh
source "${ROOT}/e8_remote.sh"
PROJECT=YOUR_GCP_PROJECT_ID
ZONE=us-central1-a
export E8_RUN_ID="${E8_RUN_ID:-e8cli}"
export E8_RUN_DIR="${E8_RUN_DIR:-${ROOT}/runs/${E8_RUN_ID}}"
BUCKET="gs://${PROJECT}-${E8_RUN_ID}"
DISK="${E8_RUN_ID}-data"
VM="${E8_RUN_ID}"
mkdir -p "${E8_RUN_DIR}"
e8_ensure_key
LABEL="$(e8_run_label)"
echo "CLI_CHECK run=${E8_RUN_ID} label=${LABEL} bucket=${BUCKET}"
e8_refuse_existing

run_gcloud storage buckets create "${BUCKET}" --project="${PROJECT}" --location=us-central1 \
  --uniform-bucket-level-access
e8_note_created buckets "${BUCKET}"
if ! run_gcloud storage buckets update "${BUCKET}" --update-labels="e8-run-id=${LABEL}"; then
  echo "BUCKET_LABEL_FAILED ${BUCKET}; teardown is already armed" >&2
fi
LIFECYCLE="$(mktemp -t e8-lifecycle)"
cat > "${LIFECYCLE}" <<'EOF'
{"rule":[{"action":{"type":"Delete"},"condition":{"age":1}}]}
EOF
run_gcloud storage buckets update "${BUCKET}" --lifecycle-file="${LIFECYCLE}"
rm -f "${LIFECYCLE}"
got="$(run_gcloud storage buckets describe "${BUCKET}" --format='value(labels.e8-run-id)')"
echo "BUCKET_DESCRIBE label=${got}"
if [[ "${got}" != "${LABEL}" ]]; then
  echo "BUCKET_LABEL_MISMATCH got=${got} want=${LABEL}" >&2
  exit 1
fi

e8_create disks "${DISK}" \
  --project="${PROJECT}" --zone="${ZONE}" \
  --type=pd-ssd --size=10GB
e8_create instances "${VM}" \
  --machine-type=e2-micro \
  --project="${PROJECT}" --zone="${ZONE}" \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-size=10GB --boot-disk-type=pd-balanced \
  --max-run-duration=20m \
  --instance-termination-action=DELETE \
  --scopes=storage-ro,compute-ro,logging-write \
  --metadata=enable-oslogin=FALSE \
  --metadata-from-file="ssh-keys=${E8_SSH_KEYS_FILE}" \
  --disk="name=${DISK},device-name=data,mode=rw,auto-delete=yes"

line="$(e8_gcloud_retry "describe ${VM}" compute instances describe "${VM}" \
  --project="${PROJECT}" --zone="${ZONE}" \
  --format='value(networkInterfaces[0].accessConfigs[0].natIP,networkInterfaces[0].networkIP)')"
# shellcheck disable=SC2086
read -r ext int <<< "${line}"
echo "CLI_IPS external=${ext} internal=${int}"
if [[ -z "${ext}" || -z "${int}" ]]; then
  echo "CLI_IPS_MISSING ${line}" >&2
  exit 1
fi
printf '%s %s %s\n' "${VM}" "${ext}" "${int}" > "${E8_RUN_DIR}/e8_hosts.txt"
: > "${E8_RUN_DIR}/e8_known_hosts"
echo "CLI_SSH via ${ext}"
e8_ssh "${VM}" "echo CLI_SSH_OK; hostname"
echo "CLI_DELETE owned resources"
down_log="${E8_RUN_DIR}/cli_down.log"
bash "${ROOT}/e8_down_draft.sh" "${E8_RUN_ID}" 7 2>&1 | tee "${down_log}"
if grep -E 'DELETE_FAILED|DELETE_GAVE_UP|TEARDOWN_LEFTOVER|LEFTOVER_UNKNOWN' "${down_log}"; then
  echo "CLI_DELETE_NOT_CLEAN" >&2
  exit 1
fi
echo "CLI_CHECK_DONE"
