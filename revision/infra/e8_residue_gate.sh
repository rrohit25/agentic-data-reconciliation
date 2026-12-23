#!/bin/bash
# Local gate for the 10M run. The destination row differs in cents, service,
# merchant, and partition. Digest, always_rerun, and recon.Proposed must return
# the same full residue, including those fields, not only the class.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${ROOT}/.venv311/bin/python"
if [[ ! -x "${PY}" ]]; then
  echo "RESIDUE_GATE_FAIL missing ${PY}" >&2
  exit 1
fi
echo "RESIDUE_GATE differing cents/service/partition"
cd "${ROOT}"
export PYSPARK_PYTHON="${PY}"
export PYSPARK_DRIVER_PYTHON="${PY}"
export SPARK_LOCAL_IP=127.0.0.1
PYTHONPATH="${ROOT}" "${PY}" -m pytest -q \
  tests/test_spark_cross_partition.py::test_digest_noncompleted_matches_record_and_recon
echo "RESIDUE_GATE_OK"
