#!/bin/bash
# Deterministic bundle. COPYFILE_DISABLE stops macOS tar from inventing
# AppleDouble files if a later step shells out to tar. The archive itself is
# written by e8_make_bundle.py (ustar, mtime 0, uid/gid 0, no xattr headers)
# because this machine's bsdtar rejects --mtime and GNU tar is not installed.
set -euo pipefail
export COPYFILE_DISABLE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:?output tarball path}"
PY="${ROOT}/.venv311/bin/python"
if [[ ! -x "${PY}" ]]; then
  PY="$(command -v python3)"
fi
"${PY}" "${ROOT}/revision/infra/e8_make_bundle.py" "${ROOT}" "${OUT}"
