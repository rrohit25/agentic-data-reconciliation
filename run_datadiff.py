"""External baseline: data-diff (Datafold, v0.11) bucketed-checksum bisection diff over DuckDB.

data-diff receives the same canonicalisation rules as every other system (as DuckDB views
that convert unit, sign, and status vocabulary), the same window, and the same key. Two
configurations: as shipped (no delay notion) and with the delay bound configured through
its update_column / max_update options. Its +/- output is post-classified with the same
class rules so class-level scores are comparable. Run with .venv311 (data-diff needs <3.12).
"""
import argparse
import json
import os
import time
import numpy as np
import duckdb
from data_diff import connect_to_table, diff_tables
from data_diff.databases import base as dd_base

from recon import gen as G, scoring as SC, systems as S
from run_perf import make_workload, WORKLOADS

QUERIES = {"n": 0, "rows": 0}
_orig_query = dd_base.Database.query


def _counting_query(self, *a, **k):
    QUERIES["n"] += 1
    r = _orig_query(self, *a, **k)
    try:
        QUERIES["rows"] += len(r) if hasattr(r, "__len__") else 0
    except TypeError:
        pass
    return r


dd_base.Database.query = _counting_query


def export(W, T, d_dir):
    os.makedirs(d_dir, exist_ok=True)
    snap = W.build_snapshot(T)
    paths = {}
    for name, cols in snap.items():
        p = f"{d_dir}/{name}.duckdb"
        if os.path.exists(p):
            os.remove(p)
        con = duckdb.connect(p)
        import pandas as pd
        con.register("df", pd.DataFrame({k: v for k, v in cols.items()}))
        con.execute("CREATE TABLE raw AS SELECT * FROM df")
        if name == "billing":
            con.execute("""CREATE VIEW canon AS SELECT txn_id, CAST(round(amount*100) AS BIGINT) AS cents,
                           CAST(currency AS INTEGER) AS currency, CAST(state AS INTEGER) AS state,
                           CAST(merchant AS BIGINT) AS merchant, event_ts FROM raw WHERE state = 0""")
        else:
            tf = W.dests[[d.name for d in W.dests].index(name)].tf
            amt = "CAST(round(amount*100) AS BIGINT)" if tf["unit"] == "dollars" else "CAST(amount AS BIGINT)"
            con.execute(f"""CREATE VIEW canon AS SELECT txn_id, {amt}*({tf['sign']}) AS cents,
                            CAST(currency AS INTEGER) AS currency, CAST(state AS INTEGER) - {tf['state_base']} AS state,
                            CAST(merchant AS BIGINT) AS merchant, event_ts FROM raw""")
        con.close()
        paths[name] = p
    return paths


def classify(diff, dest_idx, columns):
    pos = [columns.index(c) for c in ("cents", "currency", "state", "merchant")]
    minus, plus = {}, {}
    for sign, row in diff:
        k = int(row[0])
        vals = tuple(int(float(row[i])) for i in pos)
        (minus if sign == "-" else plus).setdefault(k, []).append(vals)
    txn, cls, cents = [], [], []
    for k in set(minus) | set(plus):
        m, p = minus.get(k), plus.get(k)
        if m and not p:
            c = G.MISSING
        elif p and not m:
            c = G.UNRESOLVED
        elif len(p) > 1:
            c = G.DUPLICATE
        else:
            (sc, scur, sst, sm), (dc, dcur, dst, dm) = m[0], p[0]
            if dst != sst:
                c = G.INCOMPLETE if dst in G.PRED_COMPLETED else G.BAD_TRANSFORM
            elif dc != sc and (dc == sc * 100 or dc * 100 == sc or dc == -sc):
                c = G.BAD_TRANSFORM
            else:
                c = G.ATTR_MISMATCH
        txn.append(k)
        cls.append(c)
        cents.append(m[0][0] if m else p[0][0])
    n = len(txn)
    return dict(txn_id=np.array(txn, np.int64), cls=np.array(cls, np.int8), dest=np.full(n, dest_idx, np.int8),
                cents=np.array(cents, np.int64), service=np.zeros(n, np.int16), merchant=np.zeros(n, np.int32),
                pid=np.zeros(n, np.int32))


def run_one(paths, W, spec, T, bound, threads):
    parts = []
    QUERIES.update(n=0, rows=0)
    # amount filters are applied to the diff output by source amount (a filter on both tables
    # would turn destination-side amount errors into false missing/unresolved findings)
    where = f"event_ts >= {spec.h0} AND event_ts < {spec.h1}"
    t0 = time.perf_counter()
    for di, dn in enumerate(W.dest_names()):
        if dn not in spec.dests:
            continue
        kw = dict(extra_columns=("cents", "currency", "state", "merchant"), where=where, thread_count=threads)
        if bound is not None:
            kw.update(update_column="event_ts", max_update=float(T - bound))
        a = connect_to_table({"driver": "duckdb", "filepath": paths["billing"]}, "canon", "txn_id", **kw)
        b = connect_to_table({"driver": "duckdb", "filepath": paths[dn]}, "canon", "txn_id", **kw)
        diff = list(diff_tables(a, b, threaded=True, max_threadpool_size=threads))
        parts.append(classify(diff, di, list(a.relevant_columns)))
    res = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    if spec.amount_min is not None:
        keep = (res["cents"] >= spec.amount_min) | (res["cls"] == G.UNRESOLVED)
        res = {k: v[keep] for k, v in res.items()}
    wall = time.perf_counter() - t0
    return res, wall


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="medium")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--threads", type=int, default=os.cpu_count())
    ap.add_argument("--out", default="results/datadiff.jsonl")
    a = ap.parse_args()
    n, nd = WORKLOADS[a.workload]
    W = make_workload(a.workload, nd, a.seed, 6)
    T = W.t0
    paths = export(W, T, f"data/duckdb/{a.workload}_{a.seed}")
    dest_index = {d: i for i, d in enumerate(W.dest_names())}
    h1 = int(T)
    specs = [("t1_reconcile", S.Spec(dests=tuple(W.dest_names()), h0=h1 - G.HISTORY_HOURS, h1=h1)),
             ("t2_amount", S.Spec(dests=tuple(W.dest_names()), h0=h1 - G.HISTORY_HOURS, h1=h1, amount_min=50_000)),
             ("t4_narrow", S.Spec(dests=("settlement",), h0=h1 - 72, h1=h1, amount_min=50_000))]
    with open(a.out, "a") as f:
        for cfg, bound in (("data_diff", None), ("data_diff_bounded", G.SLA_HOURS)):
            for turn, spec in specs:
                res, wall = run_one(paths, W, spec, T, bound, a.threads)
                sc = SC.score(res, SC.truth_for_spec(W, spec, T, dest_index))
                row = dict(workload=a.workload, seed=a.seed, n=W.n, systems=nd + 1, system=cfg, turn=turn, wall_s=wall,
                           queries=QUERIES["n"], diff_rows=int(len(res["txn_id"])), threads=a.threads, **sc)
                f.write(json.dumps(row) + "\n")
                print(f"{a.workload} seed={a.seed} {cfg:18s} {turn:13s} wall={wall:7.2f}s queries={QUERIES['n']:>6} "
                      f"P={sc['cls_precision']:.4f} R={sc['cls_recall']:.4f} F1={sc['cls_f1']:.4f} "
                      f"false_missing={sc['false_missing']} dup_R={sc['duplicate_recall']:.3f}", flush=True)


if __name__ == "__main__":
    main()
