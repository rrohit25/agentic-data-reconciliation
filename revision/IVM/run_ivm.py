#!/usr/bin/env python3
"""Local partition-level IVM comparison. No cloud calls.

Arms: incremental materialized view, full-refresh materialized view,
record comparison plus partition reuse, and the proposed digest planner.
Agreement is exact residue equality with a fresh always-rerun execution.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from recon import engine as E
from recon import gen as G
from recon import scoring as SC
from recon import systems as S
from recon.mv_baseline import (
    AlwaysRerun,
    IncrementalMaterializedView,
    MaterializedViewFullRefresh,
    compare_residues,
    session_script,
)

ARMS = ("ivm_partition", "mv_full_refresh", "record_reuse", "proposed")


def make_arms():
    proposed = S.Proposed()
    record = S.Proposed(digest_mode="never")
    record.name = "record_reuse"
    return {
        "ivm_partition": IncrementalMaterializedView(),
        "mv_full_refresh": MaterializedViewFullRefresh(),
        "record_reuse": record,
        "proposed": proposed,
        "always_rerun": AlwaysRerun(),
    }


def run_seed(n, dests, seed, workers):
    W = G.generate(n, dests, seed=seed, sessions=2)
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    arms = make_arms()
    for arm in arms.values():
        arm.reset()
    rows = []
    prev = None
    for k in range(2):
        T = W.t0 + k
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k else None
        prev = {name: st for name, st in E.install(snap, W.n_pid, prev, changed).items()}
        pool = mp.get_context("fork").Pool(workers)
        try:
            pool.map(int, range(workers))
            ctx = S.Ctx(pool, workers, T, W)
            for turn, spec, kind in session_script(k, T, W.dest_names()):
                produced = {}
                for name in ARMS + ("always_rerun",):
                    t0 = time.perf_counter()
                    res, acct, info = arms[name].turn(spec, ctx)
                    produced[name] = (res, acct, info, time.perf_counter() - t0)
                fresh = produced["always_rerun"][0]
                truth = SC.truth_for_spec(W, spec, T, ctx.dest_index)
                for name in ARMS:
                    res, acct, info, wall = produced[name]
                    ag = compare_residues(res, fresh)
                    sc = SC.score(res, truth)
                    row = dict(
                        record_type="turn", n=n, n_dests=dests, seed=seed, session=k,
                        turn=turn, turn_kind=kind, arm=name, strategy=info.get("strategy"),
                        wall_s=wall,
                        index_rows=int(acct.get("index_rows", 0)), rows_examined=int(acct.get("rows_scanned", 0)),
                        scan_bytes=int(acct.get("bytes_transferred", 0) + acct.get("digest_bytes", 0)),
                        reused_partitions=int(acct.get("reused_partitions", 0)),
                        cls_f1=sc["cls_f1"],
                        agree_fresh=ag["agree_fresh"],
                        n_result=ag["n_result"],
                    )
                    rows.append(row)
                    print(
                        f"seed={seed} {name:16} {turn:20} agree={ag['agree_fresh']} "
                        f"f1={sc['cls_f1']:.4f} wall={wall:.3f}s rows={row['rows_examined']} "
                        f"bytes={row['scan_bytes']}",
                        flush=True,
                    )
        finally:
            pool.close()
            pool.join()
    return rows


def cross_partition_case():
    """Destination row stored in a different hour from its source row."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from fixtures import world as W

    billing = [W.bill(41, 8000, 10, 0.3), W.bill(42, 8000, 10, 0.4)]
    W.install(billing, {"settlement": [W.settlement(41, 8000, 20), W.settlement(42, 8000, 10)]})
    ctx = W.ctx(("settlement",))
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    rows = []
    arms = make_arms()
    for arm in arms.values():
        arm.reset()
    def key_oracle(spec, ctx):
        n = E.STORES["billing"].version.shape[0]
        source = E.STORES["billing"].slice(0, n, E.SRC_COLS)
        parts = []
        for name in spec.dests:
            dest = E.STORES[name].slice(0, n, E.DST_COLS)
            residue, _ = E.compare_rows(
                source, dest, E.TF[name], ctx.dest_index[name], ctx.T, spec.bound, spec.amount_min,
            )
            parts.append(residue)
        return S.apply_spec_filter(E.concat_residues(parts), spec, ctx.dest_index)

    def record(name, phase, spec, ctx):
        t0 = time.perf_counter()
        res, acct, info = arms[name].turn(spec, ctx)
        wall = time.perf_counter() - t0
        oracle = key_oracle(spec, ctx)
        ag = compare_residues(res, oracle)
        local, _, _ = arms["always_rerun"].turn(spec, ctx)
        local_ag = compare_residues(res, local)
        row = dict(
            record_type="cross_partition", arm=name, phase=phase,
            wall_s=wall, index_rows=int(acct.get("index_rows", 0)), rows_examined=int(acct.get("rows_scanned", 0)),
            scan_bytes=int(acct.get("bytes_transferred", 0) + acct.get("digest_bytes", 0)),
            agree_fresh=ag["agree_fresh"],
            agree_partition_local_rerun=local_ag["agree_fresh"],
            strategy=info.get("strategy"),
            n_result=ag["n_result"],
        )
        print(
            f"cross {name} {phase} key_agree={ag['agree_fresh']} "
            f"local_agree={local_ag['agree_fresh']} wall={wall:.4f}",
            flush=True,
        )
        return row

    for name in ARMS:
        rows.append(record(name, "initial", spec, ctx))
    W.set_amount("settlement", 41, 8050)
    for name in ARMS:
        rows.append(record(name, "destination_update", spec, ctx))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--dests", type=int, default=2)
    ap.add_argument("--seeds", default="7,11,19")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="revision/IVM/ivm_local.jsonl")
    args = ap.parse_args()
    seeds = [int(x) for x in args.seeds.split(",")]
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    rows = []
    for seed in seeds:
        rows.extend(run_seed(args.n, args.dests, seed, args.workers))
    rows.extend(cross_partition_case())
    with open(args.out, "w") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    print("wrote", args.out, "rows", len(rows))


if __name__ == "__main__":
    main()
