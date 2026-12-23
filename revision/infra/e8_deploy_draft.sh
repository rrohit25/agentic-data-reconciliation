#!/bin/bash
# Copy the experiment code and JARs from the laptop to all five VMs, then
# require the remote bundle fingerprint to equal the local one.
# The laptop runs every scp/ssh. The master is not given a gcloud identity.
# The $150 budget is an alert only. $2.20/h is an estimate.
set -euo pipefail

if [[ "${E8_DRY_RUN:-}" != "1" && "${E8_DRAFT_EXECUTE:-}" != "I_HAVE_READ_THE_SPEC" ]]; then
  echo "Draft only. Refusing to copy code." >&2
  exit 1
fi

# shellcheck source=e8_remote.sh
source "$(cd "$(dirname "$0")" && pwd)/e8_remote.sh"

PROJECT=YOUR_GCP_PROJECT_ID
ZONE=us-central1-a
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOSTS=(e8-m e8-w1 e8-w2 e8-w3 e8-w4)
PY="${ROOT}/.venv311/bin/python"
if [[ ! -x "${PY}" ]]; then
  PY="$(command -v python3)"
fi
FP="$(cd "${ROOT}" && "${PY}" "${ROOT}/spark_recon.py" --phase fingerprint)"
LOCAL_CODE="$(printf '%s\n' "${FP}" | awk '/^code_sha256 /{print $2}')"
LOCAL_BUNDLE="$(printf '%s\n' "${FP}" | awk '/^bundle_sha256 /{print $2}')"
export E8_EXPECT_CODE="${LOCAL_CODE}"
export E8_EXPECT_BUNDLE="${LOCAL_BUNDLE}"
LOCAL_LAUNCHER="$("${PY}" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' \
  "${ROOT}/revision/infra/e8_preflight_launch.py")"
export E8_EXPECT_LAUNCHER="${LOCAL_LAUNCHER}"
echo "LOCAL_CODE ${LOCAL_CODE}"
echo "LOCAL_BUNDLE ${LOCAL_BUNDLE}"
echo "LOCAL_LAUNCHER ${LOCAL_LAUNCHER}"
if [[ -z "${LOCAL_CODE}" || -z "${LOCAL_BUNDLE}" || -z "${LOCAL_LAUNCHER}" ]]; then
  echo "local fingerprint did not parse" >&2
  exit 1
fi
BUNDLE="/tmp/e8-bundle.tgz"
bash "${ROOT}/revision/infra/e8_make_bundle.sh" "${BUNDLE}"
echo "BUNDLE ${BUNDLE} is the deterministic allowlist (no AppleDouble, no xattr headers)"

for host in "${HOSTS[@]}"; do
  echo "DEPLOY ${host}"
  run_gcloud compute ssh "${host}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="mkdir -p /opt/recon/app"
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${BUNDLE}" "${host}:/tmp/e8-bundle.tgz"
  remote="$(run_gcloud compute ssh "${host}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="tar -C /opt/recon/app -xzf /tmp/e8-bundle.tgz && cd /opt/recon/app && /opt/recon/.venv/bin/python spark_recon.py --phase fingerprint")"
  printf '%s\n' "${remote}"
  remote_code="$(printf '%s\n' "${remote}" | awk '/^code_sha256 /{print $2}')"
  remote_bundle="$(printf '%s\n' "${remote}" | awk '/^bundle_sha256 /{print $2}')"
  if [[ "${remote_code}" != "${LOCAL_CODE}" || "${remote_bundle}" != "${LOCAL_BUNDLE}" ]]; then
    echo "FINGERPRINT_MISMATCH ${host} code=${remote_code} bundle=${remote_bundle}" >&2
    exit 1
  fi
  echo "FINGERPRINT_OK ${host}"
  run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" \
    "${ROOT}/revision/infra/e8_preflight_launch.py" "${host}:/opt/recon/app/e8_preflight_launch.py"
  launcher_out="$(run_gcloud compute ssh "${host}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
    --command="/opt/recon/.venv/bin/python /opt/recon/app/e8_preflight_launch.py --print-sha")"
  printf '%s\n' "${launcher_out}"
  remote_launcher="$(printf '%s\n' "${launcher_out}" | awk '/^launcher_sha256 /{print $2}')"
  if [[ "${remote_launcher}" != "${LOCAL_LAUNCHER}" ]]; then
    echo "LAUNCHER_FINGERPRINT_MISMATCH ${host} launcher=${remote_launcher}" >&2
    exit 1
  fi
  echo "LAUNCHER_FINGERPRINT_OK ${host} ${remote_launcher}"
done
