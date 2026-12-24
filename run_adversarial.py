"""Adversarial cohort: destination rows stored under a shifted event hour (partition drift).

Every emulator system compares partition-locally, so a drifted row shows up as a false missing
row in the source partition plus an unexplained orphan in another destination partition. The
drift guard (systems.drift_guard) re-matches exactly those keys. Runs each system with the guard
off and on across drift rates; scored against planted truth, in which drifted rows are clean.
"""
import argparse
import json
import multiprocessing as mp
import time
import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC
from run_perf import session_script, WORKLOADS, make_workload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="medium")
    ap.add_argument("--seeds", default="7,8,9")
    ap.add_argument("--rates", default="0,0.001,0.005")
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--out", default="results/adversarial.jsonl")
    a = ap.parse_args()
    n, nd = WORKLOADS[a.workload]
    out = open(a.out, "a")
    for seed in map(int, a.seeds.split(",")):
        for rate in map(float, a.rates.split(",")):
            W = G.generate(n, nd, seed=seed, sessions=a.sessions, rates=dict(partition_drift=rate)) \
                if a.workload != "retail" else G.from_source("data/external/online_retail_ii.npz", nd, seed=seed,
                                                             sessions=a.sessions, rates=dict(partition_drift=rate))
            E.TF.clear()
            E.TF.update({d.name: d.tf for d in W.dests})
            n_drift = int(sum(int(np.count_nonzero(d.drift)) if d.drift is not None else 0 for d in W.dests))
            systems = [S.Proposed(guard=False) if isinstance(a_, S.Proposed) else a_ for a_ in S.all_systems()]
            for s_ in systems:
                s_.reset()
            prev = None
            for k in range(a.sessions):
                T = W.t0 + k
                snap = W.build_snapshot(T)
                prev = dict(E.install(snap, W.n_pid, prev, W.changed_pids(T - 1, T) if k else None))
                del snap
                pool = mp.get_context("fork").Pool(a.workers)
                ctx = S.Ctx(pool, a.workers, T, W)
                for sysm in systems:
                    for turn, spec in session_script(k, T, W.dest_names()):
                        w0 = time.perf_counter()
                        res, acct, info = sysm.turn(spec, ctx)
                        wall = time.perf_counter() - w0
                        truth = SC.truth_for_spec(W, spec, T, ctx.dest_index)
                        g0 = time.perf_counter()
                        res_g, gacct = S.drift_guard(res, spec, ctx)
                        gwall = time.perf_counter() - g0
                        for guard, r in (("off", res), ("on", res_g)):
                            sc = SC.score(r, truth)
                            row = dict(workload=a.workload, seed=seed, drift_rate=rate, drifted_rows=n_drift, session=k,
                                       system=sysm.name, turn=turn, strategy=info["strategy"], guard=guard,
                                       wall_s=wall + (gwall if guard == "on" else 0.0),
                                       bytes_moved=acct["bytes_transferred"] + acct["digest_bytes"]
                                       + (gacct["bytes_transferred"] if guard == "on" else 0),
                                       rematched=gacct["rematched"] if guard == "on" else 0,
                                       unresolved_found=int(np.count_nonzero(r["cls"] == G.UNRESOLVED)),
                                       **{x: sc[x] for x in ("cls_precision", "cls_recall", "cls_f1", "false_missing",
                                                             "n_findings", "n_truth")})
                            out.write(json.dumps(row, default=float) + "\n")
                        out.flush()
                        if turn == "t1_reconcile":
                            print(f"seed={seed} drift={rate} k={k} {sysm.name:18s} F1 off={SC.score(res, truth)['cls_f1']:.4f} "
                                  f"on={SC.score(res_g, truth)['cls_f1']:.4f} rematched={gacct['rematched']} "
                                  f"guard={gwall * 1e3:.1f}ms", flush=True)
                pool.close()
                pool.join()
    out.close()


if __name__ == "__main__":
    main()
