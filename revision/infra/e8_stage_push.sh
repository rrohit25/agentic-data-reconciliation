#!/bin/bash
# Runs on the master. Streams the Parquet tree to each worker over the
# internal network. The laptop is not in the data path.
set -u
SRC="${1:?parquet directory}"
STATUS="${2:?status path}"
KEY=/mnt/data/e8_stage_ed25519
HOSTS=/mnt/data/e8_stage_hosts
USER_NAME="${E8_STAGE_USER:-$(whoami)}"
remove_key() {
  shred -u "${KEY}" 2>/dev/null || rm -f "${KEY}"
}
trap remove_key EXIT
mkdir -p /mnt/data/logs "$(dirname "${STATUS}")"
write_status() {
  local tmp="${STATUS}.tmp.$$"
  printf '%s\n' "$1" > "${tmp}"
  mv -f "${tmp}" "${STATUS}"
}
write_status STAGE_RUNNING
if [[ ! -d "${SRC}" ]]; then
  write_status "STAGE_FAIL missing ${SRC}"
  exit 1
fi
if [[ ! -f "${KEY}" || ! -f "${HOSTS}" ]]; then
  write_status "STAGE_FAIL missing key or host list"
  exit 1
fi
while read -r name ip; do
  [[ -n "${name}" && -n "${ip}" ]] || continue
  echo "STAGE_PUSH ${name} ${ip}"
  if ! tar -C "${SRC}" -czf - . | ssh -i "${KEY}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
      -o UserKnownHostsFile=/mnt/data/e8_stage_known_hosts \
      "${USER_NAME}@${ip}" "mkdir -p '${SRC}' && tar -C '${SRC}' -xzf -"; then
    write_status "STAGE_FAIL ${name} ${ip}"
    exit 1
  fi
done < "${HOSTS}"
shred -u "${KEY}" 2>/dev/null || rm -f "${KEY}"
write_status STAGE_OK
