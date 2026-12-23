"""H4 robustness: heavy-tailed delivery delays and two notions of ground truth.

On-time lag is either the default (exponential, mean 0.7 h, capped inside the 6 h SLA) or
lognormal(ln 0.7 h, sigma) with no cap, so a fraction of legitimate rows arrive after the SLA.
For each detector bound b we score the reported missing rows against
  contractual truth: absent at T and older than the catalog SLA (what the SLA promises), and
  eventual truth:    the row never arrives at all (what an analyst ultimately cares about).
Reported rows that do arrive later are transient findings ("flaps"). Detection latency for a row
that never arrives is b hours after its event time.
"""
import argparse
import json
import multiprocessing as mp
import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC
from run_perf import WORKLOADS

BOUNDS = (0.0, 1.0, 2.0, 4.0, 6.0, 8.0, 12.0, 24.0, 48.0)
SCENARIOS = {"capped_exp": None, "lognormal_s1.0": 1.0, "lognormal_s1.5": 1.5, "lognormal_s2.0": 2.0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="medium")
    ap.add_argument("--seeds", default="7,8,9")
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--out", default="results/h4_robust.jsonl")
    a = ap.parse_args()
    n, nd = WORKLOADS[a.workload]
    out = open(a.out, "a")
    for seed in map(int, a.seeds.split(",")):
        for scen, sigma in SCENARIOS.items():
            W = G.generate(n, nd, seed=seed, sessions=1, rates=dict(lag_sigma=sigma))
            E.TF.clear()
            E.TF.update({d.name: d.tf for d in W.dests})
            T = W.t0
            E.install(W.build_snapshot(T), W.n_pid)
            pool = mp.get_context("fork").Pool(a.workers)
            ctx = S.Ctx(pool, a.workers, T, W)
            base = S.Spec(dests=tuple(W.dest_names()), h0=int(T) - G.HISTORY_HOURS, h1=int(T))
            contract = SC.truth_for_spec(W, base, T, ctx.dest_index, bound=G.SLA_HOURS)
            c_miss = contract[0][contract[1] == G.MISSING]
            m = (W.src["hour"] >= base.h0) & (W.src["hour"] < base.h1) & W.eligible
            ev, late = [], []
            for d in W.dests:
                di = ctx.dest_index[d.name]
                never = m & np.isinf(d.arrival)
                ev.append(SC._keys(np.full(int(never.sum()), di), W.src["txn_id"][never]))
                lt = m & np.isfinite(d.arrival) & (d.arrival > W.src["event_ts"] + G.SLA_HOURS)
                late.append(int(lt.sum()))
            ev = np.concatenate(ev)
            # Empirical per-destination bound: quantile of lags already observed at T (arrived rows only).
            adaptive = {}
            for q in (0.99, 0.999):
                adaptive[f"q{q}"] = {d.name: float(np.quantile(
                    (d.arrival - W.src["event_ts"])[m & (d.arrival <= T)], q)) for d in W.dests}
            for b in list(BOUNDS) + list(adaptive):
                if isinstance(b, str):
                    parts = [S.ConvLocked().turn(S.Spec(dests=(dn,), h0=base.h0, h1=base.h1, bound=adaptive[b][dn]), ctx)[0]
                             for dn in base.dests]
                    res = E.concat_residues(parts)
                else:
                    res, _, _ = S.ConvLocked().turn(S.Spec(dests=base.dests, h0=base.h0, h1=base.h1, bound=b), ctx)
                rep = SC._keys(res["dest"][res["cls"] == G.MISSING], res["txn_id"][res["cls"] == G.MISSING])
                tp_c, tp_e = len(np.intersect1d(rep, c_miss)), len(np.intersect1d(rep, ev))
                row = dict(workload=a.workload, seed=seed, scenario=scen, lag_sigma=sigma, bound_h=b,
                           late_beyond_sla_rows=int(sum(late)), reported_missing=int(len(rep)),
                           contract_true=int(len(c_miss)), eventual_true=int(len(ev)),
                           contract_precision=tp_c / len(rep) if len(rep) else 1.0,
                           contract_recall=tp_c / len(c_miss) if len(c_miss) else 1.0,
                           eventual_precision=tp_e / len(rep) if len(rep) else 1.0,
                           eventual_recall=tp_e / len(ev) if len(ev) else 1.0,
                           transient_flaps=int(len(rep) - tp_e),
                           detection_latency_h=b if not isinstance(b, str) else float(np.mean(list(adaptive[b].values()))),
                           adaptive_bounds=adaptive[b] if isinstance(b, str) else None)
                out.write(json.dumps(row) + "\n")
                out.flush()
                print(f"seed={seed} {scen:15s} b={str(b):>6} reported={len(rep):7d} contractP={row['contract_precision']:.4f} "
                      f"contractR={row['contract_recall']:.4f} eventualP={row['eventual_precision']:.4f} "
                      f"eventualR={row['eventual_recall']:.4f} flaps={row['transient_flaps']}", flush=True)
            pool.close()
            pool.join()
    out.close()


if __name__ == "__main__":
    main()
