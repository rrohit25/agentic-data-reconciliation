#!/bin/bash
# Fail before any VM is created if the tarball the VM will extract does not
# fingerprint identically to the laptop tree.
set -euo pipefail
export COPYFILE_DISABLE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${ROOT}/.venv311/bin/python"
if [[ ! -x "${PY}" ]]; then
  PY="$(command -v python3)"
fi
WORK="$(mktemp -d)"
cleanup() { rm -rf "${WORK}"; }
trap cleanup EXIT
BUNDLE="${WORK}/bundle.tgz"
bash "${ROOT}/revision/infra/e8_make_bundle.sh" "${BUNDLE}"

"${PY}" - "${BUNDLE}" <<'PY'
import gzip, sys, tarfile
path = sys.argv[1]
raw = gzip.open(path, "rb").read()
if b"LIBARCHIVE.xattr" in raw or b"com.apple.provenance" in raw or b"SCHILY.xattr" in raw:
    raise SystemExit("BUNDLE_GATE_FAIL archive contains macOS xattr headers")
with tarfile.open(path, "r:gz") as tar:
    names = [m.name for m in tar.getmembers()]
bad = [n for n in names if n.startswith("._") or "/._" in n or n.endswith(".DS_Store") or n.endswith("/.DS_Store")]
if bad:
    raise SystemExit("BUNDLE_GATE_FAIL sidecar members: " + " ".join(bad))
print(f"BUNDLE_LIST files={len(names)}")
for n in names:
    print(f"BUNDLE_MEMBER {n}")
PY

mkdir -p "${WORK}/extract"
# Plain extract, the same shape the VM runs: tar -xzf, no macOS metadata flags.
COPYFILE_DISABLE=1 /usr/bin/tar -C "${WORK}/extract" -xzf "${BUNDLE}"

laptop="$("${PY}" "${ROOT}/spark_recon.py" --phase fingerprint)"
extracted="$("${PY}" "${WORK}/extract/spark_recon.py" --phase fingerprint)"
lap_code="$(printf '%s\n' "${laptop}" | awk '/^code_sha256 /{print $2}')"
lap_bundle="$(printf '%s\n' "${laptop}" | awk '/^bundle_sha256 /{print $2}')"
ext_code="$(printf '%s\n' "${extracted}" | awk '/^code_sha256 /{print $2}')"
ext_bundle="$(printf '%s\n' "${extracted}" | awk '/^bundle_sha256 /{print $2}')"
echo "LAPTOP_CODE ${lap_code}"
echo "LAPTOP_BUNDLE ${lap_bundle}"
echo "EXTRACT_CODE ${ext_code}"
echo "EXTRACT_BUNDLE ${ext_bundle}"
if [[ -z "${lap_code}" || -z "${lap_bundle}" || "${lap_code}" != "${ext_code}" || "${lap_bundle}" != "${ext_bundle}" ]]; then
  echo "BUNDLE_GATE_FAIL laptop and extracted fingerprints differ" >&2
  exit 1
fi
echo "BUNDLE_GATE_OK code=${lap_code} bundle=${lap_bundle}"
