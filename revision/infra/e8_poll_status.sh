#!/bin/bash
# Wait only on the wrapper status file. A Python completion is not enough.
# On timeout the caller copies logs and tears the cluster down.
set -euo pipefail

STATUS="${1:?status file}"
TIMEOUT="${2:-${E8_POLL_TIMEOUT_SEC:-30}}"
LOG_DEST="${3:-}"
deadline=$((SECONDS + TIMEOUT))

while (( SECONDS < deadline )); do
  if [[ -f "${STATUS}" ]]; then
    set +e
    python3 - "${STATUS}" <<'PY'
import json, sys
doc = json.load(open(sys.argv[1], encoding="utf-8"))
print(doc.get("status"), doc.get("stage"), doc.get("exit_code"))
if doc.get("status") == "PASSED":
    raise SystemExit(0)
raise SystemExit(2)
PY
    rc=$?
    set -e
    exit "${rc}"
  fi
  sleep 0.2
done

echo "TIMEOUT waiting for ${STATUS}" >&2
if [[ -n "${LOG_DEST}" && -n "${E8_LOG:-}" && -f "${E8_LOG}" ]]; then
  mkdir -p "${LOG_DEST}"
  cp "${E8_LOG}" "${LOG_DEST}/" || true
fi
exit 3
