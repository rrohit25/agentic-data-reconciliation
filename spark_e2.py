"""E2 arms on Spark: materialized view with full refresh, and always-rerun.

Session script and filter/refresh rules are recon.mv_baseline. The record
comparator is spark_recon.faithful_record, checked against the emulator's
always-rerun residue (engine.compare_rows via ConvLocked).

Local check (no cluster, no Kafka):

    .venv311/bin/python spark_e2.py --validate --n 1000000 --seed 7 --sessions 2
"""
import argparse
import json
import multiprocessing as mp
import os
import shutil
import sys
import tempfile
import time

from pyspark.sql import SparkSession

from recon import engine as E
from recon import gen as G
from recon import systems as S
from recon.mv_baseline import (
    AlwaysRerun, MaterializedViewFullRefresh, compare_residues, session_script,
)
from spark_recon import SparkSystem, export_snapshot


def emulator_residues(W, sessions, workers):
    """Fresh execution and the emulator materialized view, keyed by (session, turn)."""
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    arms = {
        "always_rerun": AlwaysRerun(),
        "mv_full_refresh": MaterializedViewFullRefresh(),
    }
    for arm in arms.values():
        arm.reset()
    prev = None
    out = {}
    ctx_mp = mp.get_context("fork")
    for k in range(sessions):
        T = W.t0 + k
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k else None
        prev = {name: st for name, st in E.install(snap, W.n_pid, prev, changed).items()}
        del snap
        pool = ctx_mp.Pool(workers)
        try:
            pool.map(int, range(workers))
            ctx = S.Ctx(pool, workers, T, W)
            for turn, spec, _kind in session_script(k, T, W.dest_names()):
                produced = {}
                for name, arm in arms.items():
                    res, _acct, _info = arm.turn(spec, ctx)
                    produced[name] = res
                out[(k, turn)] = produced
        finally:
            pool.close()
            pool.join()
    return out


def _local_spark():
    py = os.environ.get("RECON_PYTHON", sys.executable)
    os.environ["PYSPARK_PYTHON"] = py
    spark = (SparkSession.builder.master("local[2]").appName("e8-e2-validate")
             .config("spark.pyspark.python", py)
             .config("spark.driver.memory", "4g")
             .config("spark.sql.shuffle.partitions", "8")
             .config("spark.sql.adaptive.enabled", "true")
             .config("spark.ui.showConsoleProgress", "false")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def spark_residues(W, sessions, spark, root):
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    arms = {
        "always_rerun": SparkSystem("always_rerun"),
        "mv_full_refresh": SparkSystem("mv_full_refresh"),
    }
    prev = None
    out = {}
    info_out = {}
    for k in range(sessions):
        T = W.t0 + k
        paths, counts = export_snapshot(W, T, root)
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k else None
        prev = {name: st for name, st in E.install(snap, W.n_pid, prev, changed).items()}
        del snap
        versions = {name: st.version for name, st in prev.items()}
        kafka_changed = {name: set(int(p) for p in pids) for name, pids in (changed or {}).items()}
        kafka_changed["_records"] = int(sum(len(v) for v in kafka_changed.values()))

        def _changed(memo={"hit": False}, payload=kafka_changed):
            if memo["hit"]:
                return {k: (set(v) if k != "_records" else 0) for k, v in payload.items()}
            memo["hit"] = True
            return {k: (set(v) if k != "_records" else payload["_records"]) for k, v in payload.items()}

        ctx = dict(W=W, T=T, paths=paths, counts=counts,
                   dest_index={d: i for i, d in enumerate(W.dest_names())},
                   tf={d.name: d.tf for d in W.dests},
                   changed=_changed, versions=versions)
        for turn, spec, _kind in session_script(k, T, W.dest_names()):
            produced = {}
            infos = {}
            for name, arm in arms.items():
                t0 = time.perf_counter()
                res, info = arm.turn(spark, ctx, spec)
                info = dict(info)
                info["wall_s"] = time.perf_counter() - t0
                produced[name] = res
                infos[name] = info
            out[(k, turn)] = produced
            info_out[(k, turn)] = infos
    return out, info_out


def validate(n, seed, sessions, workers):
    print(f"[validate] n={n:,} seed={seed} sessions={sessions} spark=local[2]", flush=True)
    t0 = time.perf_counter()
    W = G.generate(n, 2, seed=seed, sessions=sessions)
    print(f"[validate] generated in {time.perf_counter() - t0:.1f}s", flush=True)
    fresh = emulator_residues(W, sessions, workers)
    root = tempfile.mkdtemp(prefix="e8val_")
    spark = _local_spark()
    rows = []
    try:
        got, infos = spark_residues(W, sessions, spark, root)
        all_ok = True
        for k in range(sessions):
            for turn, _spec, kind in session_script(k, W.t0 + k, W.dest_names()):
                fresh_res = fresh[(k, turn)]["always_rerun"]
                emu_mv = fresh[(k, turn)]["mv_full_refresh"]
                for arm in ("always_rerun", "mv_full_refresh"):
                    ag = compare_residues(got[(k, turn)][arm], fresh_res)
                    ag_mv = compare_residues(got[(k, turn)][arm], emu_mv) if arm == "mv_full_refresh" else None
                    info = infos[(k, turn)][arm]
                    ok = bool(ag["agree_fresh"]) and (ag_mv is None or ag_mv["agree_fresh"])
                    all_ok = all_ok and ok
                    row = dict(seed=seed, n=n, session=k, turn=turn, kind=kind, arm=arm,
                               agree_fresh=ag["agree_fresh"], n_result=ag["n_result"], n_fresh=ag["n_fresh"],
                               n_only_arm=ag["n_only_arm"], n_only_fresh=ag["n_only_fresh"],
                               agree_emulator_mv=(None if ag_mv is None else ag_mv["agree_fresh"]),
                               strategy=info.get("strategy"), wall_s=info.get("wall_s"),
                               read_s=info.get("read_s", 0), hash_s=info.get("digest_agg_s", info.get("hash_s", 0)),
                               shuffle_s=info.get("shuffle_s", 0), kafka_s=info.get("kafka_s", 0),
                               rows_scanned=info.get("rows_scanned", 0), bytes=info.get("bytes", 0),
                               probe_bytes=info.get("probe_bytes", 0), guard_s=info.get("guard_s", 0))
                    rows.append(row)
                    flag = "OK" if ok else "DISAGREE"
                    print(f"  {flag:8} {arm:16} s{k} {turn:20} {kind:24} "
                          f"n={ag['n_result']} fresh={ag['n_fresh']} "
                          f"only_arm={ag['n_only_arm']} only_fresh={ag['n_only_fresh']} "
                          f"read={row['read_s']:.2f}s wall={row['wall_s']:.2f}s "
                          f"rows={row['rows_scanned']} bytes={row['bytes']}", flush=True)
        print("AGREEMENT", "PASS" if all_ok else "FAIL", flush=True)
        return all_ok, rows
    finally:
        spark.stop()
        shutil.rmtree(root, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default="revision/infra/e8_validate_1m.json")
    a = ap.parse_args()
    if not a.validate:
        raise SystemExit("Cloud execution is the draft runner. This entry point is the local residue check (--validate).")
    ok, rows = validate(a.n, a.seed, a.sessions, a.workers)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump({"pass": ok, "rows": rows}, f, indent=1)
    print(f"wrote {a.out}", flush=True)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
