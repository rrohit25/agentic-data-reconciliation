"""Block seeds 8 and 9 unless the copied seed-7 JSONL matches the completion.

The completion's jsonl field is a VM path. This checker reads the file beside
the completion and ignores that absolute path.
"""
import argparse
import hashlib
import json
import os

from run_perf import WORKLOADS
from spark_recon import E2_ARMS, E2_TURNS, code_sha256


def workload_shape(name):
    """Same (n, dests) pair generate uses. No separate 10M default."""
    if name not in WORKLOADS:
        raise SystemExit(f"unknown workload {name}")
    n, dests = WORKLOADS[name]
    if n is None:
        raise SystemExit(f"workload {name} has no fixed row count")
    return int(n), int(dests)


def jsonl_beside(completion_path):
    """The copied JSONL sits next to the copied completion. Never the VM path."""
    comp = os.path.abspath(completion_path)
    base = os.path.basename(comp)
    if base.endswith(".completion.json"):
        name = base[: -len(".completion.json")] + ".jsonl"
        return os.path.join(os.path.dirname(comp), name)
    return ""


def load_rows(jsonl_path):
    rows = []
    with open(jsonl_path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            rows.append(json.loads(line))
    return rows


def evaluate(path, run_id, code_hash=None, *, seed=7, workload, n, n_dests,
             require_promotion=True, require_cluster=True):
    problems = []
    doc = json.load(open(path, encoding="utf-8"))
    code_hash = code_hash if code_hash is not None else code_sha256()
    if doc.get("run_id") != run_id:
        problems.append(f"run_id {doc.get('run_id')} != {run_id}")
    if doc.get("status") != "PASSED":
        problems.append(f"status {doc.get('status')}")
    if doc.get("seed") != seed:
        problems.append(f"seed {doc.get('seed')}")
    if require_promotion and doc.get("promote_next_seeds") is not True:
        problems.append("promote_next_seeds is not true")
    bench = doc.get("benchmark") or {}
    if bench.get("n") != n:
        problems.append(f"n {bench.get('n')} != {n}")
    if bench.get("n_dests") != n_dests:
        problems.append(f"n_dests {bench.get('n_dests')} != {n_dests}")
    if bench.get("workload") != workload:
        problems.append(f"workload {bench.get('workload')}")
    if int(bench.get("sessions") or 0) != 2 or bench.get("e2_script") is not True:
        problems.append("benchmark is not the two-session E2 script")
    local_master = str(doc.get("spark_master", "")).startswith("local")
    if require_cluster and not local_master:
        if int(bench.get("executors") or 0) != 4:
            problems.append(f"executors {bench.get('executors')} != 4")
        if bench.get("cdc") != "kafka":
            problems.append("benchmark did not use Kafka CDC")
    if doc.get("code_sha256") != code_hash:
        problems.append("code_sha256 does not equal the current source hash")
    jsonl = jsonl_beside(path)
    if not jsonl or not os.path.isfile(jsonl):
        problems.append("copied jsonl missing beside the completion")
        return problems
    digest = hashlib.sha256(open(jsonl, "rb").read()).hexdigest()
    if digest != doc.get("jsonl_sha256"):
        problems.append("result hash does not match jsonl_sha256")
    rows = load_rows(jsonl)
    if len(rows) != 42:
        problems.append(f"jsonl rows {len(rows)} != 42")
        return problems
    keys = [(r.get("system"), r.get("session"), r.get("turn")) for r in rows]
    if len(keys) != len(set(keys)):
        problems.append("jsonl has duplicate system/session/turn keys")
    expected = {(arm, int(i >= 4), turn) for arm in E2_ARMS for i, turn in enumerate(E2_TURNS)}
    if set(keys) != expected:
        problems.append("jsonl coverage differs from the six-arm, two-session turn matrix")
    local = str(doc.get("spark_master", "")).startswith("local")
    expected_hosts = {f"e8-w{i}" for i in range(1, 5)}
    expected_cache = {f"{host}=dropped" for host in expected_hosts | {"e8-m"}}
    for row in rows:
        if row.get("run_id") != run_id:
            problems.append(f"row run_id {row.get('run_id')} != {run_id}")
            break
        if (row.get("seed"), row.get("workload"), row.get("n"), row.get("n_dests")) != (seed, workload, n, n_dests):
            problems.append("row seed, workload, n, or n_dests differs from the run")
            break
        if require_cluster and not local:
            if set(row.get("observed_executor_hosts", "").split(",")) != expected_hosts:
                problems.append("row does not record all four observed Spark workers")
                break
            if set(row.get("os_page_cache", "").split()) != expected_cache:
                problems.append("row does not record successful cache drops on all five hosts")
                break
        if row.get("agree_fresh") is not True:
            problems.append(f"agree_fresh is not true for {row.get('system')} {row.get('turn')}")
            break
        if require_cluster and not local and int(row.get("executors") or 0) != 4:
            problems.append(f"row executors {row.get('executors')} != 4")
            break
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("run_id")
    parser.add_argument("--timed-run", action="store_true", help="validate a newly copied timed run")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--workload", default=None)
    parser.add_argument("--n", type=int, default=None)
    parser.add_argument("--n-dests", type=int, default=None)
    args = parser.parse_args()
    if args.timed_run:
        if args.workload is None or args.n is None or args.n_dests is None:
            parser.error("timed-run requires --workload, --n, and --n-dests from WORKLOADS")
    else:
        # Seeds 8 and 9 are gated on the large pilot. That pair comes from
        # WORKLOADS, not from a default shared with the timed-run path.
        large_n, large_dests = workload_shape("large")
        args.workload, args.n, args.n_dests = "large", large_n, large_dests
    problems = evaluate(args.path, args.run_id, seed=args.seed, workload=args.workload,
                        n=args.n, n_dests=args.n_dests, require_promotion=not args.timed_run)
    if problems:
        print("PILOT_REJECT", "; ".join(problems))
        raise SystemExit(2)
    print("TIMED_RUN_OK" if args.timed_run else "PILOT_OK", args.run_id)


if __name__ == "__main__":
    main()
