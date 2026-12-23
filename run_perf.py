"""Benchmark matrix (paper Section 4.2-4.5): H2, H3, latency, throughput, cost, completeness.

Each session k runs at snapshot T0+k after the CDC delta for that hour has landed.
Turns (gold specifications; specification accuracy itself is H1, measured separately):
  t1 reconcile billing against every destination, last 7 days
  t2 only transactions at or above an amount threshold          (refinement)
  t3 group t2 by processing service                             (refinement + aggregation)
  t4 settlement only, last 72 hours                             (refinement)
  t5 settlement only, 7 days, 12-hour permitted delay           (not a refinement)
"""
import argparse
import json
import multiprocessing as mp
import os
import resource
import time
import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC

WORKLOADS = {
    "small": (100_000, 1),
    "medium": (1_000_000, 2),
    "large": (10_000_000, 4),
    "xlarge": (100_000_000, 4),
    "retail": (None, 2),          # UCI Online Retail II, 1,067,371 real rows, 3 systems
}
RETAIL_NPZ = "data/external/online_retail_ii.npz"


def make_workload(workload, nd, seed, sessions):
    n, _ = WORKLOADS[workload]
    if workload == "retail":
        return G.from_source(RETAIL_NPZ, nd, seed=seed, sessions=sessions)
    return G.generate(n, nd, seed=seed, sessions=sessions)
BANDWIDTH_BPS = 125e6     # 1 Gbit/s modelled source-to-engine link
RTT_S = 0.001             # modelled per remote call
THRESHOLDS = (50_000, 100_000, 200_000)


def session_script(k, T, dests):
    h1 = int(T)
    h0 = h1 - G.HISTORY_HOURS
    amin = THRESHOLDS[k % len(THRESHOLDS)]
    t1 = S.Spec(dests=tuple(dests), h0=h0, h1=h1)
    t2 = S.Spec(dests=tuple(dests), h0=h0, h1=h1, amount_min=amin)
    t3 = S.Spec(dests=tuple(dests), h0=h0, h1=h1, amount_min=amin, group_by="service")
    t4 = S.Spec(dests=("settlement",), h0=h1 - 72, h1=h1, amount_min=amin)
    t5 = S.Spec(dests=("settlement",), h0=h0, h1=h1, bound=12.0)
    return [("t1_reconcile", t1), ("t2_amount", t2), ("t3_group_service", t3), ("t4_narrow", t4), ("t5_new_delay", t5)]


def modeled_transfer_s(acct, workers):
    return (acct["bytes_transferred"] + acct["digest_bytes"]) / BANDWIDTH_BPS + np.ceil(acct["remote_calls"] / workers) * RTT_S


def elig_per_pid(store, n_pid):
    st = store.cols
    pid = st["hour"].astype(np.int64) * G.SHARDS + st["shard"]
    return np.bincount(pid[st["state"] == G.COMPLETED], minlength=n_pid)


def run(workload, sessions, workers, out_path, seed, systems=None, n_dests=None, tag=None):
    n, nd = WORKLOADS[workload]
    nd = n_dests or nd
    t_gen = time.time()
    W = make_workload(workload, nd, seed, sessions)
    n = W.n
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    print(f"[{workload}] generated n={n:,} dests={nd} in {time.time() - t_gen:.1f}s", flush=True)
    systems = systems or S.all_systems()
    for s in systems:
        s.reset()
    ctx_mp = mp.get_context("fork")
    prev = None
    out = open(out_path, "a")
    for k in range(sessions):
        T = W.t0 + k
        t_b = time.time()
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k > 0 else None
        prev = {n_: st for n_, st in E.install(snap, W.n_pid, prev, changed).items()}
        del snap
        epp = elig_per_pid(E.STORES["billing"], W.n_pid)
        print(f"[{workload}] session {k} T={T} snapshot built in {time.time() - t_b:.1f}s", flush=True)
        pool = ctx_mp.Pool(workers)
        pool.map(int, range(workers))  # warm workers
        ctx = S.Ctx(pool, workers, T, W)
        order = systems[k % len(systems):] + systems[:k % len(systems)]
        truth_cache = {}
        for sysm in order:
            for turn_name, spec in session_script(k, T, W.dest_names()):
                c0 = time.process_time()
                w0 = time.perf_counter()
                res, acct, info = sysm.turn(spec, ctx)
                extra = {}
                if spec.group_by == "service":
                    m = res["service"] >= 0
                    u, c = np.unique(res["service"][m], return_counts=True)
                    extra["n_service_groups"] = int(len(u))
                    extra["top_service_share"] = float(c.max() / c.sum()) if len(c) else 0.0
                if turn_name == "t1_reconcile":
                    gk, _ = SC.shared_window_groups(res, epp)
                wall = time.perf_counter() - w0
                parent_cpu = time.process_time() - c0
                key = (spec.dests, spec.h0, spec.h1, spec.bound, spec.amount_min)
                if key not in truth_cache:
                    truth_cache[key] = SC.truth_for_spec(W, spec, T, ctx.dest_index)
                sc = SC.score(res, truth_cache[key])
                if turn_name == "t1_reconcile":
                    sc.update(SC.score_groups(gk, res, W, spec, T, ctx.dest_index))
                scope_rows = int(np.count_nonzero((W.src["hour"] >= spec.h0) & (W.src["hour"] < spec.h1))) * len(spec.dests)
                row = dict(workload=workload, tag=tag, n=n, systems=nd + 1, workers=workers, seed=seed, session=k, T=T,
                           system=sysm.name, turn=turn_name, strategy=info["strategy"], wall_s=wall,
                           cpu_s=acct["cpu_s"] + parent_cpu, modeled_transfer_s=modeled_transfer_s(acct, workers),
                           scope_source_rows=scope_rows, **{k_: v for k_, v in acct.items() if k_ != "cpu_s"},
                           **extra, **sc)
                row["modeled_e2e_s"] = row["wall_s"] + row["modeled_transfer_s"]
                out.write(json.dumps(row, default=float) + "\n")
                out.flush()
                print(f"  {sysm.name:18s} {turn_name:17s} {info['strategy']:24s} wall={wall:7.3f}s "
                      f"scan={acct['rows_scanned']:>11,} xfer={acct['bytes_transferred'] / 1e6:9.2f}MB "
                      f"dig={acct['digest_bytes'] / 1e6:6.2f}MB F1={sc['cls_f1']:.4f} R={sc['cls_recall']:.4f} "
                      f"fm={sc['false_missing']}", flush=True)
        pool.close()
        pool.join()
    out.close()
    ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    rc = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1e6
    print(f"[{workload}] done. parent maxrss={ru:.0f}MB child maxrss={rc:.0f}MB", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="small", choices=list(WORKLOADS))
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--dests", type=int, default=None)
    ap.add_argument("--ablation", action="store_true", help="add proposed with digest forced always/never")
    ap.add_argument("--only", default=None, help="comma-separated system names")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--out", default="results/perf.jsonl")
    a = ap.parse_args()
    systems = S.all_systems()
    if a.ablation:
        systems += [S.Proposed("always"), S.Proposed("never")]
    if a.only:
        systems = [s for s in systems if s.name in a.only.split(",")]
    run(a.workload, a.sessions, a.workers, a.out, a.seed, systems, a.dests, a.tag)
