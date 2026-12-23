#!/bin/bash
# The frozen call list(map.keys()) fails when keys() is not a Python iterable.
# The launcher counts keySet().iterator() and may replace only live_executors.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${ROOT}/.venv311/bin/python"
cd "${ROOT}"
PYTHONPATH="${ROOT}/revision/infra" "${PY}" - <<'PY'
import importlib.util
import json
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "e8_preflight_launch", "revision/infra/e8_preflight_launch.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class It:
    def __init__(self, xs):
        self.xs = list(xs)
    def hasNext(self):
        return bool(self.xs)
    def next(self):
        return self.xs.pop(0)

class KeySet:
    def iterator(self):
        return It(["<driver>", "e8-w1", "e8-w2", "e8-w3", "e8-w4"])

class JavaMap:
    def keySet(self):
        return KeySet()
    def keys(self):
        return object()

try:
    list(JavaMap().keys())
    raise SystemExit("frozen keys() call was iterable")
except TypeError as exc:
    if "not iterable" not in str(exc):
        raise

n = mod.java_map_size(JavaMap())
if n != 5:
    raise SystemExit(f"java_map_size={n}")

import types
frozen = types.ModuleType("frozen")

def old(spark):
    return 0, "frozen"
frozen.live_executors = old
frozen.preflight_read = "untouched"
frozen.code_sha256 = lambda: "abc"
mod.install_patch(frozen)
if frozen.live_executors is not mod.live_executors:
    raise SystemExit("patch did not install live_executors")
if frozen.preflight_read != "untouched":
    raise SystemExit("patch changed preflight_read")

# A second attribute change must be refused.
frozen.other = 1
before = {k: id(vars(frozen)[k]) for k in vars(frozen) if not k.startswith("_")}
frozen.other = 2
frozen.live_executors = lambda spark: None
changed = sorted(k for k in before if id(vars(frozen)[k]) != before[k])
if changed != ["live_executors", "other"]:
    raise SystemExit(f"detector saw {changed}")

sha = mod.launcher_sha256()
if len(sha) != 64:
    raise SystemExit(f"bad launcher_sha256 {sha}")
with tempfile.TemporaryDirectory() as td:
    path = Path(td) / "completion.json"
    path.write_text(json.dumps({"code_sha256": "453cb847", "status": "PASSED"}))
    mod.stamp_completion(path)
    payload = json.loads(path.read_text())
    if payload["code_sha256"] != "453cb847" or payload["launcher_sha256"] != sha:
        raise SystemExit(f"stamp payload {payload}")
print("PREFLIGHT_LAUNCH_OK", n, sha)
PY
HASH="$("${PY}" -c 'import spark_recon; print(spark_recon.code_sha256())')"
if [[ ! "${HASH}" =~ ^[0-9a-f]{64}$ ]]; then
  echo "HASH_BAD ${HASH}" >&2
  exit 1
fi
echo "PREFLIGHT_LAUNCH_HASH ${HASH}"
