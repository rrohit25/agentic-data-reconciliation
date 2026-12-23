#!/bin/bash
# Drop the page cache on every host in /opt/recon/e8_cache_hosts.
# Prints one host=result token per line for the result row.
set -u
HOSTS="${E8_CACHE_HOSTS:-/opt/recon/e8_cache_hosts}"
KEY="${E8_CACHE_KEY:-/opt/recon/cache_ed25519}"
if [[ ! -f "${HOSTS}" || ! -f "${KEY}" ]]; then
  echo "cache_drop_unconfigured" >&2
  exit 1
fi
rc=0
while read -r name ip; do
  [[ -n "${name}" && -n "${ip}" ]] || continue
  drop='sync && echo 3 | sudo -n tee /proc/sys/vm/drop_caches >/dev/null'
  if [[ "${name}" == "e8-m" ]]; then
    cmd=(bash -c "${drop}")
  else
    cmd=(ssh -n -i "${KEY}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new
         -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=2
         -o UserKnownHostsFile=/opt/recon/cache_known_hosts "${USER}@${ip}" "${drop}")
  fi
  if "${cmd[@]}"; then
    printf '%s=dropped\n' "${name}"
  else
    printf '%s=drop_failed\n' "${name}"
    rc=1
  fi
done < "${HOSTS}"
exit "${rc}"
