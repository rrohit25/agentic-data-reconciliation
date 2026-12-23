#!/bin/bash
# Two processes, the way the pipeline runs up and then deploy.
# The child unsets E8_STAGE_KEY, sources e8_remote.sh, and calls e8_ssh / e8_scp.
# E8_GCLOUD is unset, so those functions take the real ssh and scp branch.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SSHD="${SSHD:-/usr/sbin/sshd}"
if [[ ! -x "${SSHD}" ]]; then
  echo "SSH_INTEGRATION_FAIL sshd is not installed" >&2
  exit 1
fi

WORK="$(mktemp -d)"
cleanup() {
  if [[ -n "${SSHD_PID:-}" ]]; then
    kill "${SSHD_PID}" 2>/dev/null || true
    wait "${SSHD_PID}" 2>/dev/null || true
  fi
  rm -rf "${WORK}"
}
trap cleanup EXIT

missing="${WORK}/missing-run"
mkdir -p "${missing}"
printf 'e8-m 127.0.0.1 10.0.0.2\n' > "${missing}/e8_hosts.txt"
set +e
# shellcheck disable=SC2016
missing_out="$(env -u E8_STAGE_KEY -u E8_GCLOUD bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2"
e8_ssh e8-m true
' _ "${ROOT}/e8_remote.sh" "${missing}" 2>&1)"
missing_rc=$?
set -e
if [[ "${missing_rc}" -eq 0 ]] || [[ "${missing_out}" != *"STATE_MISSING"* ]]; then
  echo "SSH_INTEGRATION_FAIL missing state rc=${missing_rc} out=${missing_out}" >&2
  exit 1
fi
echo "STATE_MISSING_REFUSED"

RUN="${WORK}/run"
mkdir -p "${RUN}"
# shellcheck disable=SC2016
env -u E8_GCLOUD bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2" E8_RUN_ID=ssh-integration
e8_ensure_key
' _ "${ROOT}/e8_remote.sh" "${RUN}"

# shellcheck disable=SC2016
child_key="$(env -u E8_STAGE_KEY -u E8_GCLOUD bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2"
e8_load_state
printf "%s\n" "$E8_STAGE_KEY"
' _ "${ROOT}/e8_remote.sh" "${RUN}")"
if [[ "${child_key}" != "${RUN}/e8_stage_ed25519" || ! -f "${child_key}" ]]; then
  echo "SSH_INTEGRATION_FAIL child did not load the key path from state.env" >&2
  exit 1
fi
echo "STATE_ACROSS_PROCESSES ${child_key}"

# Live7 died here: bash 3.2 with set -u rejects an empty "${port[@]}".
# The dry-run shim never enters this branch, so a stub ssh has to.
printf 'e8-m 127.0.0.1 10.0.0.2\n' > "${RUN}/e8_hosts.txt"
stub="${WORK}/stubbin"
mkdir -p "${stub}"
cat > "${stub}/ssh" <<'EOF'
#!/bin/bash
printf '%s\n' "$@" > "${E8_ARGV_FILE}"
exit 0
EOF
cat > "${stub}/scp" <<'EOF'
#!/bin/bash
printf '%s\n' "$@" > "${E8_ARGV_FILE}"
exit 0
EOF
chmod +x "${stub}/ssh" "${stub}/scp"
# shellcheck disable=SC2016
env -u E8_STAGE_KEY -u E8_SSH_PORT -u E8_GCLOUD \
  E8_ARGV_FILE="${WORK}/ssh.argv" PATH="${stub}:${PATH}" \
  bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2"
e8_ssh e8-m true
' _ "${ROOT}/e8_remote.sh" "${RUN}"
if grep -qx -- '-p' "${WORK}/ssh.argv"; then
  echo "SSH_INTEGRATION_FAIL empty port still passed -p" >&2
  exit 1
fi
if ! grep -q 'BatchMode=yes' "${WORK}/ssh.argv"; then
  echo "SSH_INTEGRATION_FAIL stub ssh was not invoked" >&2
  exit 1
fi
echo "EMPTY_PORT_SSH_OK"
# shellcheck disable=SC2016
env -u E8_STAGE_KEY -u E8_SSH_PORT -u E8_GCLOUD \
  E8_ARGV_FILE="${WORK}/scp.argv" PATH="${stub}:${PATH}" \
  bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2"
e8_scp "$3" "e8-m:/tmp/payload"
' _ "${ROOT}/e8_remote.sh" "${RUN}" "${WORK}/payload.txt"
if grep -qx -- '-P' "${WORK}/scp.argv"; then
  echo "SSH_INTEGRATION_FAIL empty port still passed -P to scp" >&2
  exit 1
fi
echo "EMPTY_PORT_SCP_OK"

ssh-keygen -q -t ed25519 -N "" -f "${WORK}/hostkey"
cp "${RUN}/e8_stage_ed25519.pub" "${WORK}/authorized_keys"
chmod 600 "${WORK}/authorized_keys"
PORT=2229
while nc -z 127.0.0.1 "${PORT}" 2>/dev/null; do
  PORT=$((PORT + 1))
done
cat > "${WORK}/sshd_config" <<EOF
Port ${PORT}
ListenAddress 127.0.0.1
HostKey ${WORK}/hostkey
PidFile ${WORK}/sshd.pid
AuthorizedKeysFile ${WORK}/authorized_keys
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
UsePAM no
StrictModes no
Subsystem sftp internal-sftp
EOF

"${SSHD}" -D -f "${WORK}/sshd_config" -E "${WORK}/sshd.log" &
SSHD_PID=$!
sleep 0.4
if ! kill -0 "${SSHD_PID}" 2>/dev/null; then
  echo "SSH_INTEGRATION_FAIL sshd exited" >&2
  cat "${WORK}/sshd.log" >&2 || true
  exit 1
fi

printf 'e8-m 127.0.0.1 10.0.0.2\n' > "${RUN}/e8_hosts.txt"
ssh-keyscan -p "${PORT}" -T 5 127.0.0.1 > "${RUN}/e8_known_hosts" 2>/dev/null || true

# shellcheck disable=SC2016
got="$(env -u E8_STAGE_KEY -u E8_GCLOUD bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2" E8_SSH_PORT="$3"
e8_ssh e8-m "printf hello-from-child"
' _ "${ROOT}/e8_remote.sh" "${RUN}" "${PORT}")"
if [[ "${got}" != "hello-from-child" ]]; then
  echo "SSH_INTEGRATION_FAIL e8_ssh output=${got}" >&2
  cat "${WORK}/sshd.log" >&2 || true
  exit 1
fi

src="${WORK}/payload.txt"
echo "payload" > "${src}"
dest="${WORK}/copied.txt"
# shellcheck disable=SC2016
env -u E8_STAGE_KEY -u E8_GCLOUD bash -c '
set -euo pipefail
source "$1"
export E8_RUN_DIR="$2" E8_SSH_PORT="$3"
e8_scp "$4" "e8-m:$5"
' _ "${ROOT}/e8_remote.sh" "${RUN}" "${PORT}" "${src}" "${dest}"
if [[ "$(cat "${dest}")" != "payload" ]]; then
  echo "SSH_INTEGRATION_FAIL e8_scp did not land the file" >&2
  exit 1
fi
echo "SSH_INTEGRATION_OK"
