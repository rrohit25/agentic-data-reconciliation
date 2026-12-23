"""Cluster preflight entry. The hashed sources are not modified.

live_executors() does list(javaMap.keys()). On a real Spark cluster Py4J
returns that as a JavaObject, and list() raises TypeError. This process
loads the frozen module, replaces only live_executors, and checks that no
other attribute changed. Benchmark phases do not use this process.

launcher_sha256 is the sha256 of this file's bytes. It is not part of
code_sha256. --print-sha prints it. --stamp-completion writes it into an
existing completion record next to code_sha256, without loading Spark.
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path


def launcher_sha256(path=None):
    path = Path(path) if path else Path(__file__).resolve()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def java_map_size(jmap):
    """Count keys through keySet().iterator(). Java maps have keySet, not a Python keys() view."""
    it = jmap.keySet().iterator()
    n = 0
    while it.hasNext():
        it.next()
        n += 1
    return n


def live_executors(spark):
    master = spark.sparkContext.master
    if str(master).startswith("local"):
        return int(spark.sparkContext.defaultParallelism), "local"
    # The driver is one entry. Workers are the rest, matching the frozen len-1.
    n = java_map_size(spark.sparkContext._jsc.sc().getExecutorMemoryStatus())
    return max(0, n - 1), "cluster"


def install_patch(mod):
    """Replace live_executors and refuse any other module attribute change.

    Only names stored on the module are compared. Bound-method wrappers from
    dir() on an instance are a new object on every getattr, so they are not
    attributes of the frozen module.
    """
    names = sorted(k for k in vars(mod) if not k.startswith("_"))
    before = {k: id(vars(mod)[k]) for k in names}
    mod.live_executors = live_executors
    after_names = sorted(k for k in vars(mod) if not k.startswith("_"))
    if after_names != names:
        added = sorted(set(after_names) - set(names))
        removed = sorted(set(names) - set(after_names))
        raise SystemExit(f"LAUNCHER_PATCH_REFUSED added={added} removed={removed}")
    changed = sorted(k for k in names if id(vars(mod)[k]) != before[k])
    if changed != ["live_executors"]:
        raise SystemExit(f"LAUNCHER_PATCH_REFUSED changed={changed}")
    if mod.live_executors is not live_executors:
        raise SystemExit("LAUNCHER_PATCH_REFUSED live_executors was not installed")
    print("LAUNCHER_PATCH_OK live_executors", flush=True)


def load_frozen(path):
    spec = importlib.util.spec_from_file_location("spark_recon_main", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    install_patch(mod)
    return mod


def stamp_completion(path):
    """Add launcher_sha256 beside code_sha256. Do not touch the JSONL or the residue rows."""
    path = Path(path)
    if not path.is_file():
        print(f"STAMP_ABSENT {path}", flush=True)
        return
    payload = json.loads(path.read_text())
    if "code_sha256" not in payload:
        raise SystemExit(f"STAMP_REFUSED {path} has no code_sha256")
    payload["launcher_sha256"] = launcher_sha256()
    payload["launcher_patch"] = "live_executors only; not used by phase run"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)
    print(f"STAMP_OK launcher_sha256 {payload['launcher_sha256']} code_sha256 {payload['code_sha256']}", flush=True)


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--print-sha":
        print("launcher_sha256", launcher_sha256(), flush=True)
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--stamp-completion":
        stamp_completion(sys.argv[2])
        return
    path = Path(__file__).resolve().parent / "spark_recon.py"
    if not path.is_file():
        path = Path("/opt/recon/app/spark_recon.py")
    mod = load_frozen(path)
    print("launcher_sha256", launcher_sha256(), flush=True)
    print("code_sha256", mod.code_sha256(), flush=True)
    mod.main()


if __name__ == "__main__":
    main()
