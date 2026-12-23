"""H4: permitted-interval boundary vs treating absence as immediate (paper 4.5, Discussion).

Sweeps the detector's delay bound while ground truth always uses the catalog SLA, so a
bound that is too tight is charged false missing records and a bound that is too wide
is charged missed true missing records.
"""
import argparse
import json
import multiprocessing as mp
import os
import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC
from run_perf import WORKLOADS

BOUNDS = (0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 24.0)


def main(workload, workers, out_path, seed):
    n, nd = WORKLOADS[workload]
    W = G.generate(n, nd, seed=seed, sessions=1)
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    T = W.t0
    E.install(W.build_snapshot(T), W.n_pid)
    pool = mp.get_context("fork").Pool(workers)
    ctx = S.Ctx(pool, workers, T, W)
    sla_spec = S.Spec(dests=tuple(W.dest_names()), h0=int(T) - G.HISTORY_HOURS, h1=int(T))
    truth = SC.truth_for_spec(W, sla_spec, T, ctx.dest_index, bound=G.SLA_HOURS)
    with open(out_path, "a") as f:
        for b in BOUNDS:
            spec = S.Spec(dests=sla_spec.dests, h0=sla_spec.h0, h1=sla_spec.h1, bound=b)
            res, acct, _ = S.ConvLocked().turn(spec, ctx)
            sc = SC.score(res, truth)
            row = dict(workload=workload, n=n, seed=seed, bound_h=b, sla_h=G.SLA_HOURS, **sc)
            f.write(json.dumps(row) + "\n")
            print(f"bound={b:5.1f}h missing P={sc['missing_precision']:.4f} R={sc['missing_recall']:.4f} "
                  f"F1={sc['missing_f1']:.4f} false_missing={sc['false_missing']:>6} "
                  f"found={sc['missing_n_found']:>7} true={sc['missing_n_true']:>7} overall_F1={sc['cls_f1']:.4f}")
    pool.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="medium")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="results/h4.jsonl")
    a = ap.parse_args()
    main(a.workload, a.workers, a.out, a.seed)
