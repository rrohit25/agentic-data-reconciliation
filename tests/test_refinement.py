"""Randomised check of the H3 refinement rule.

Safe pairs (is_refinement true): the proposed system's narrowed answer must equal a fresh exact
comparison (conv_locked) on the new specification, row for row.
Unsafe pairs (bound change, destination outside the old set, wider time range, looser amount):
is_refinement must be false, and we measure how wrong a naive filter of the old residue would be.

Usage: PYTHONPATH=. .venv/bin/python tests/test_refinement.py [--pairs 200] [--out results/refinement_tests.json]
"""
import argparse
import json
import multiprocessing as mp
import random
import numpy as np

from recon import gen as G, engine as E, systems as S


def multiset(res):
    from collections import Counter
    return Counter(zip(*(res[k].tolist() for k in ("dest","txn_id","cls","pid","cents","service","merchant"))))


def keyset(res):
    return set(zip(res["dest"].tolist(), res["txn_id"].tolist(), res["cls"].tolist()))


def rand_spec(rng, dests, T):
    h1 = int(T)
    ds = tuple(sorted(rng.sample(dests, rng.randint(1, len(dests)))))
    a = rng.randint(h1 - G.HISTORY_HOURS, h1 - 1)
    b = rng.randint(a + 1, h1)
    amin = rng.choice([None, 0, 10_000, 50_000, 100_000, 200_000])
    return S.Spec(dests=ds, h0=a, h1=b, bound=rng.choice([6.0, 6.0, 6.0, 3.0, 12.0]), amount_min=amin)


def refine(rng, old, dests):
    ds = tuple(sorted(rng.sample(list(old.dests), rng.randint(1, len(old.dests)))))
    a = rng.randint(old.h0, old.h1 - 1)
    b = rng.randint(a + 1, old.h1)
    base = old.amount_min or 0
    amin = old.amount_min if rng.random() < 0.3 else base + rng.choice([0, 1, 5_000, 50_000, 150_000])
    return S.Spec(dests=ds, h0=a, h1=b, bound=old.bound, amount_min=amin)


def break_(rng, old, dests, T):
    kind = rng.choice(["bound", "dest", "time", "amount"])
    if kind == "bound":
        return kind, S.Spec(dests=old.dests, h0=old.h0, h1=old.h1, bound=old.bound + rng.choice([-3.0, 6.0]),
                            amount_min=old.amount_min)
    if kind == "dest":
        extra = [d for d in dests if d not in old.dests]
        if not extra:
            return break_(rng, old, dests, T)
        return kind, S.Spec(dests=tuple(sorted(old.dests + (rng.choice(extra),))), h0=old.h0, h1=old.h1,
                            bound=old.bound, amount_min=old.amount_min)
    if kind == "time":
        if old.h0 > int(T) - G.HISTORY_HOURS:
            return kind, S.Spec(dests=old.dests, h0=old.h0 - rng.randint(1, old.h0 - (int(T) - G.HISTORY_HOURS)),
                                h1=old.h1, bound=old.bound, amount_min=old.amount_min)
        if old.h1 < int(T):
            return kind, S.Spec(dests=old.dests, h0=old.h0, h1=old.h1 + 1, bound=old.bound, amount_min=old.amount_min)
        return break_(rng, old, dests, T)
    if not old.amount_min:
        return break_(rng, old, dests, T)
    return kind, S.Spec(dests=old.dests, h0=old.h0, h1=old.h1, bound=old.bound,
                        amount_min=max(0, old.amount_min - rng.choice([1, 10_000, old.amount_min])) or None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200_000)
    ap.add_argument("--dests", type=int, default=3)
    ap.add_argument("--pairs", type=int, default=200)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="results/refinement_tests.json")
    a = ap.parse_args()
    rng = random.Random(42)
    W = G.generate(a.n, a.dests, seed=17, sessions=3)
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    prev = None
    summary = dict(safe_pairs=0, safe_mismatch=0, unsafe_pairs=0, unsafe_accepted=0,
                   unsafe_naive_wrong=0, unsafe_naive_missed_rows=0, unsafe_naive_extra_rows=0, by_kind={})
    for k in range(3):
        T = W.t0 + k
        snap = W.build_snapshot(T)
        prev = dict(E.install(snap, W.n_pid, prev, W.changed_pids(T - 1, T) if k else None))
        pool = mp.get_context("fork").Pool(a.workers)
        ctx = S.Ctx(pool, a.workers, T, W)
        exact = S.ConvLocked()
        for _ in range(a.pairs // 3):
            old = rand_spec(rng, W.dest_names(), T)
            prop = S.Proposed()
            prop.reset()
            old_res, _, _ = prop.turn(old, ctx)
            if rng.random() < 0.6:
                new = refine(rng, old, W.dest_names())
                assert S.is_refinement(new, old), (old, new)
                got, _, info = prop.turn(new, ctx)
                want, _, _ = exact.turn(new, ctx)
                summary["safe_pairs"] += 1
                if multiset(got) != multiset(want):
                    summary["safe_mismatch"] += 1
                    print("SAFE MISMATCH", old, new, info, len(keyset(got) ^ keyset(want)))
            else:
                kind, new = break_(rng, old, W.dest_names(), T)
                summary["unsafe_pairs"] += 1
                bk = summary["by_kind"].setdefault(kind, dict(pairs=0, naive_wrong=0))
                bk["pairs"] += 1
                if S.is_refinement(new, old):
                    summary["unsafe_accepted"] += 1
                    print("UNSAFE ACCEPTED", kind, old, new)
                naive = keyset(S.apply_spec_filter(old_res, new, ctx.dest_index))
                fresh = exact.turn(new, ctx)[0]
                want = keyset(fresh)
                if naive != want:
                    summary["unsafe_naive_wrong"] += 1
                    bk["naive_wrong"] += 1
                    summary["unsafe_naive_missed_rows"] += len(want - naive)
                    summary["unsafe_naive_extra_rows"] += len(naive - want)
                got, _, _ = prop.turn(new, ctx)
                if multiset(got) != multiset(fresh):
                    summary["safe_mismatch"] += 1
                    print("PROPOSED WRONG ON UNSAFE PAIR", kind, old, new)
        pool.close()
        pool.join()
    print(json.dumps(summary, indent=1))
    json.dump(summary, open(a.out, "w"), indent=1)
    assert summary["safe_mismatch"] == 0 and summary["unsafe_accepted"] == 0


if __name__ == "__main__":
    main()
