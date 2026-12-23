#!/bin/bash
# Local stand-in for the VM mount script. No cloud, no root, no real disk.
# Stubs replace blkid, mount, findmnt, and sudo. The tree-mode findmnt trap
# is a stub that exits 0 with no output when called as `findmnt -t nfs`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
MOUNT="${ROOT}/e8_mount_data.sh"
fail=0

expect_ok() {
  local name="$1"
  shift
  local out err rc
  out="$(mktemp)"
  err="$(mktemp)"
  set +e
  "$@" >"${out}" 2>"${err}"
  rc=$?
  set -e
  if [[ "${rc}" -ne 0 ]]; then
    echo "FAIL ${name} exit ${rc}" >&2
    echo "stdout: $(cat "${out}")" >&2
    echo "stderr: $(cat "${err}")" >&2
    fail=1
  else
    echo "PASS ${name}"
  fi
  rm -f "${out}" "${err}"
}

expect_fail() {
  local name="$1"
  local needle="$2"
  shift 2
  local out err rc
  out="$(mktemp)"
  err="$(mktemp)"
  set +e
  "$@" >"${out}" 2>"${err}"
  rc=$?
  set -e
  if [[ "${rc}" -eq 0 ]]; then
    echo "FAIL ${name} expected non-zero" >&2
    fail=1
  elif ! grep -F -q "${needle}" "${err}" && ! grep -F -q "${needle}" "${out}"; then
    echo "FAIL ${name} missing cause: ${needle}" >&2
    echo "stdout: $(cat "${out}")" >&2
    echo "stderr: $(cat "${err}")" >&2
    fail=1
  else
    echo "PASS ${name}"
  fi
  rm -f "${out}" "${err}"
}

run_case() {
  local mode="$1"
  local work bin dev mnt fstab
  work="$(mktemp -d)"
  bin="${work}/bin"
  mkdir -p "${bin}"
  dev="${work}/disk"
  mnt="${work}/mnt"
  fstab="${work}/fstab"
  : > "${dev}"

  cat > "${bin}/sudo" <<'EOF'
#!/bin/bash
exec "$@"
EOF
  cat > "${bin}/blkid" <<'EOF'
#!/bin/bash
if [[ "${STUB_BLKID_RC:-1}" -eq 0 ]]; then exit 0; fi
exit 1
EOF
  cat > "${bin}/mkfs.ext4" <<'EOF'
#!/bin/bash
echo "MKFS $*" >> "${STUB_LOG}"
exit 0
EOF
  cat > "${bin}/mountpoint" <<'EOF'
#!/bin/bash
exit 1
EOF
  cat > "${bin}/mount" <<'EOF'
#!/bin/bash
echo "MOUNT_CALL $*" >> "${STUB_LOG}"
if [[ "${1:-}" == "-o" && -n "${STUB_MARKER:-}" ]]; then
  dest="${!#}"
  printf '%s\n' "${STUB_MARKER}" > "${dest}/.e8_run_id"
fi
exit "${STUB_MOUNT_RC:-0}"
EOF
  cat > "${bin}/umount" <<'EOF'
#!/bin/bash
exit 0
EOF
  cat > "${bin}/findmnt" <<'EOF'
#!/bin/bash
printf '%s\n' "$*" >> "${STUB_LOG}"
if [[ "$1" == "-t" && "$2" == "nfs" ]]; then
  # Tree mode: success and no lines. The mount script must not treat this as NFS.
  echo "TREE_MODE_FIND_NFS" >> "${STUB_LOG}"
  exit 0
fi
joined="$*"
if [[ "${joined}" == *"-t nfs,nfs4"* ]]; then
  if [[ -n "${STUB_NFS:-}" ]]; then
    printf '%s\n' "${STUB_NFS}"
    exit 0
  fi
  exit 1
fi
if [[ "${joined}" == *"FSTYPE"* ]]; then
  printf '%s\n' "${STUB_FSTYPE:-ext4}"
  exit 0
fi
if [[ "${joined}" == *"SOURCE"* ]]; then
  printf '%s\n' "${STUB_SOURCE:-/dev/disk/by-id/google-data}"
  exit 0
fi
if [[ "${joined}" == *"--target"* ]]; then
  echo "no mount at target" >&2
  exit 1
fi
exit 0
EOF
  cat > "${bin}/chown" <<'EOF'
#!/bin/bash
echo "CHOWN $*" >> "${STUB_LOG}"
exit 0
EOF
  chmod +x "${bin}/sudo" "${bin}/blkid" "${bin}/mkfs.ext4" "${bin}/mountpoint" "${bin}/mount" "${bin}/umount" "${bin}/findmnt" "${bin}/chown"

  export PATH="${bin}:${PATH}"
  export STUB_LOG="${work}/stub.log"
  export E8_DEV="${dev}"
  export E8_MNT="${mnt}"
  export E8_FSTAB="${fstab}"
  export E8_DEV_WAIT_TRIES=1
  export E8_DEV_WAIT_SLEEP=0
  export E8_RUN_ID=logic-run
  : > "${STUB_LOG}"

  case "${mode}" in
    ok)
      bash "${MOUNT}"
      grep -q "MKFS -F ${dev}" "${STUB_LOG}"
      grep -F -q " ${mnt} " "${fstab}"
      if grep -q "TREE_MODE_FIND_NFS" "${STUB_LOG}"; then
        echo "mount script called tree-mode findmnt -t nfs" >&2
        exit 1
      fi
      ;;
    nfs)
      STUB_NFS="/srv 10.0.0.5:/export nfs" bash "${MOUNT}"
      ;;
    absent)
      rm -f "${dev}"
      bash "${MOUNT}"
      ;;
    mount_fail)
      STUB_MOUNT_RC=32 bash "${MOUNT}"
      ;;
    bad_fstype)
      STUB_FSTYPE=nfs bash "${MOUNT}"
      ;;
    unmarked)
      STUB_BLKID_RC=0 bash "${MOUNT}"
      ;;
    marked)
      STUB_BLKID_RC=0 STUB_MARKER=logic-run bash "${MOUNT}"
      if grep -q "MKFS -F ${dev}" "${STUB_LOG}"; then
        echo "marked disk was formatted again" >&2
        exit 1
      fi
      ;;
    *)
      echo "unknown mode ${mode}" >&2
      exit 2
      ;;
  esac
}

expect_ok "ext4 pd-ssd, empty nfs list" run_case ok
expect_fail "nfs line is a failure and is logged" "10.0.0.5:/export" run_case nfs
expect_fail "missing device names the path" "device absent" run_case absent
expect_fail "mount failure names the mountpoint" "mount " run_case mount_fail
expect_fail "non-ext4 fstype is logged" "fstype=nfs" run_case bad_fstype
expect_fail "existing filesystem without marker" "no marker" run_case unmarked
expect_ok "marker for this run keeps the filesystem" run_case marked

if [[ "${fail}" -ne 0 ]]; then
  echo "MOUNT_LOGIC_FAIL"
  exit 1
fi
echo "MOUNT_LOGIC_OK"
