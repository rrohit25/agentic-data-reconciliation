#!/bin/bash
# Format and mount this VM's own pd-ssd at /mnt/data. There is no NFS server
# and no NFS client. Each machine's Parquet lives on this disk.
#
# Do not test NFS with the exit status of plain `findmnt -t nfs`. util-linux
# findmnt defaults to tree mode (flags |= FL_TREE) and -t does not turn that
# off. create_treenode() returns 0 after walking the mount tree even when the
# type filter added no lines, and main() turns that into exit 0. The live
# preflight log is that case: mkfs.ext4 finished, findmnt printed nothing, and
# this script still failed. List mode (-l) returns 1 when no line matches.
# Emptiness is the printed list, not the tree-mode status.
set -euo pipefail

DEV="${E8_DEV:-/dev/disk/by-id/google-data}"
MNT="${E8_MNT:-/mnt/data}"
FSTAB="${E8_FSTAB:-/etc/fstab}"
WAIT_TRIES="${E8_DEV_WAIT_TRIES:-10}"
WAIT_SLEEP="${E8_DEV_WAIT_SLEEP:-2}"

die() {
  echo "MOUNT_FAILED $*" >&2
  exit 1
}

found=0
try=0
while [[ "${try}" -lt "${WAIT_TRIES}" ]]; do
  if [[ -e "${DEV}" ]]; then
    found=1
    break
  fi
  try=$((try + 1))
  echo "MOUNT waiting for ${DEV} (${try}/${WAIT_TRIES})" >&2
  sleep "${WAIT_SLEEP}"
done
if [[ "${found}" -ne 1 ]]; then
  echo "MOUNT_FAILED device absent after ${WAIT_TRIES} tries: ${DEV}" >&2
  ls -l /dev/disk/by-id >&2 || echo "MOUNT_FAILED /dev/disk/by-id not readable" >&2
  exit 1
fi

: "${E8_RUN_ID:?MOUNT requires E8_RUN_ID}"
if blkid "${DEV}" >/dev/null 2>&1; then
  mark=""
  probe="$(mktemp -d)"
  if sudo mount -o ro "${DEV}" "${probe}"; then
    mark="$(cat "${probe}/.e8_run_id" 2>/dev/null || true)"
    sudo umount "${probe}" || true
  fi
  rm -rf "${probe}"
  if [[ "${mark}" != "${E8_RUN_ID}" ]]; then
    die "data disk ${DEV} already has a filesystem and no marker for run ${E8_RUN_ID}"
  fi
  echo "MOUNT marker matches ${E8_RUN_ID}; keeping filesystem"
else
  echo "MOUNT mkfs.ext4 ${DEV} (blkid found no filesystem)"
  sudo mkfs.ext4 -F "${DEV}" || die "mkfs.ext4 failed on ${DEV}"
fi

sudo mkdir -p "${MNT}" || die "mkdir ${MNT} failed"
if [[ -f "${FSTAB}" ]] && grep -v '^[[:space:]]*#' "${FSTAB}" | grep -F -q " ${MNT} "; then
  echo "MOUNT fstab already has ${MNT}"
else
  echo "${DEV} ${MNT} ext4 defaults,nofail 0 2" | sudo tee -a "${FSTAB}" >/dev/null \
    || die "could not append ${DEV} to ${FSTAB}"
fi

if sudo mountpoint -q "${MNT}"; then
  echo "MOUNT ${MNT} is already a mountpoint"
else
  if ! sudo mount "${MNT}"; then
    echo "MOUNT_FAILED mount ${MNT} failed (fstab entry for the pd-ssd)" >&2
    findmnt --target "${MNT}" >&2 || echo "MOUNT_FAILED findmnt --target ${MNT} found nothing" >&2
    exit 1
  fi
  echo "MOUNT mounted ${MNT}"
fi

sudo mkdir -p "${MNT}/parquet" "${MNT}/results" "${MNT}/logs" \
  || die "mkdir ${MNT}/{parquet,results,logs} failed"
sudo chown -R "${USER}:${USER}" "${MNT}" || die "chown ${MNT} to ${USER} failed"
printf '%s\n' "${E8_RUN_ID}" | sudo tee "${MNT}/.e8_run_id" >/dev/null \
  || die "could not write run marker on ${MNT}"

# -l is list mode. A non-zero status with an empty capture means no nfs/nfs4 mount.
nfs_list="$(findmnt -l -n -o TARGET,SOURCE,FSTYPE -t nfs,nfs4 2>&1 || true)"
if [[ -n "${nfs_list}" ]]; then
  echo "MOUNT_FAILED nfs or nfs4 is mounted. This design has no shared filesystem." >&2
  printf '%s\n' "${nfs_list}" >&2
  exit 1
fi
echo "MOUNT no nfs or nfs4 mount"

src="$(findmnt -n -o SOURCE --target "${MNT}" 2>/dev/null || true)"
fst="$(findmnt -n -o FSTYPE --target "${MNT}" 2>/dev/null || true)"
if [[ "${fst}" != "ext4" ]]; then
  echo "MOUNT_FAILED ${MNT} source=${src:-unknown} fstype=${fst:-unknown} (want ext4 on ${DEV})" >&2
  exit 1
fi
echo "MOUNT_OK source=${src} fstype=${fst} target=${MNT}"
