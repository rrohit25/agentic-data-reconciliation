#!/bin/bash
# Start the pipeline so a closed terminal or a sleeping display does not kill it.
# caffeinate -dimsu keeps the Mac awake. nohup keeps the process if this shell exits.
# The 10M benchmark still starts only when E8_MODE is not preflight.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
RUN_DIR="${E8_RUN_DIR:-${ROOT}/runs/e8_launch}"
mkdir -p "${RUN_DIR}"
LOG="${RUN_DIR}/pipeline.log"
PIDFILE="${RUN_DIR}/pipeline.pid"
echo "LAUNCH caffeinate -dimsu nohup log=${LOG}"
# shellcheck disable=SC2094
caffeinate -dimsu nohup bash "${ROOT}/e8_pipeline_draft.sh" "$@" >> "${LOG}" 2>&1 &
echo $! | tee "${PIDFILE}"
echo "LAUNCH_PID $(cat "${PIDFILE}")"
