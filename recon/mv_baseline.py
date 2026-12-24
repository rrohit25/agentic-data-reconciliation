"""Materialized-result baseline for the E2 comparison.

The view stores the reconciliation residue of the current specification.
An eligible follow-up (a refinement: fewer destinations, a nested hour window,
the same delay bound, and an amount threshold that only rises) is answered by
filtering that residue. Any other follow-up, and any new snapshot, recomputes
the whole current specification with the record-level comparator and replaces
the stored result. That recompute is a materialized view with full refresh.

The always-rerun ablation uses the same record-level comparator and discards
the result after every turn.
"""
import numpy as np

from . import engine as E
from . import gen as G
from . import systems as S


AMOUNT_CENTS = 100_000
LOOSE_BOUND_H = 12.0
NARROW_HOURS = 72


def zero_acct():
    return dict(
        rows_scanned=0, rows_transferred=0, bytes_transferred=0, digest_bytes=0,
        remote_calls=0, digest_partitions=0, digest_clean_partitions=0,
        record_partitions=0, cpu_s=0.0, work_bytes_peak=0, reused_partitions=0,
    )


class MaterializedViewFullRefresh(S.System):
    """Conventional baseline: filter the stored result, or refresh all of it.

    The stored result is valid for one snapshot version, the same token the
    proposed system uses. Equal logical time T is not that version: a same-time
    insert bumps a partition version and the view is recomputed.
    """

    name = "mv_full_refresh"

    def __init__(self):
        self.reset()

    def reset(self):
        self.spec = None
        self.res = None
        self.T = None
        self.token = None
        self.ready = False

    def _token(self, spec):
        p0, p1 = (int(x) for x in spec.pid_range())
        return S.snapshot_token(spec.dests, p0, p1)

    def turn(self, spec, ctx):
        if not S.hour_aligned(spec):
            return E._empty_residue(), zero_acct(), dict(
                strategy="unsupported", maintenance="unsupported", reason="non-hour-aligned boundary",
            )
        token_ok = (
            self.ready and self.token is not None and self.spec is not None
            and self._token(self.spec) == self.token
        )
        if token_ok and self.T == ctx.T and S.is_refinement(spec, self.spec):
            kept = S.apply_spec_filter(self.res, spec, ctx.dest_index)
            self.spec, self.res = spec, kept
            self.token = self._token(spec)
            return kept, zero_acct(), dict(
                strategy="filter_materialized_result",
                maintenance="follow_up",
            )
        locked = S.ConvLocked()
        residue, acct, _info = locked.turn(spec, ctx)
        initial = not self.ready
        self.spec, self.res, self.T = spec, residue, ctx.T
        self.token = self._token(spec)
        self.ready = True
        return residue, acct, dict(
            strategy="initial_materialization" if initial else "materialized view with full refresh",
            maintenance="initial" if initial else "refresh",
        )


class IncrementalMaterializedView(S.System):
    """Partition-level incremental view.

    A refinement on an unchanged snapshot filters the stored residue, the same
    answer a full-refresh view gives. Any other turn recomputes only the
    partitions whose billing or destination version changed. A delay-bound
    change recomputes partitions that are not closed under both the old bound
    and the new bound, because waiting versus missing depends on the bound.
    Partitions older than both bounds are reused when their versions match.
    """

    name = "ivm_partition"

    def __init__(self):
        self.reset()

    def reset(self):
        self.cache = S._PartitionCache()
        self.contexts = {}
        self.spec = None
        self.res = None
        self.T = None
        self.token = None
        self.bound = None
        self.ready = False

    def _token(self, spec):
        p0, p1 = (int(x) for x in spec.pid_range())
        return S.snapshot_token(spec.dests, p0, p1)

    def turn(self, spec, ctx):
        if not S.hour_aligned(spec):
            return E._empty_residue(), zero_acct(), dict(
                strategy="unsupported", maintenance="unsupported", reason="non-hour-aligned boundary",
            )
        token_ok = (
            self.ready and self.token is not None and self.spec is not None
            and self._token(self.spec) == self.token
        )
        if token_ok and self.T == ctx.T and self.bound == spec.bound and S.is_refinement(spec, self.spec):
            kept = S.apply_spec_filter(self.res, spec, ctx.dest_index)
            self.spec, self.res = spec, kept
            self.token = self._token(spec)
            return kept, zero_acct(), dict(strategy="filter_incremental_view", maintenance="follow_up")

        p0, p1 = spec.pid_range()
        src = E.STORES["billing"]
        sv = src.version
        new_lim = S._closed_pid_limit(ctx.T, spec.bound)
        tasks, parts, reused = [], [], 0
        for d in spec.dests:
            dv = E.STORES[d].version
            stale = []
            for p in range(p0, p1):
                cached = self.cache.get(d, p, sv[p], dv[p])
                # The previous query may have skipped this partition.
                stamp = self.contexts.get((d, p))
                compatible = stamp is not None and (
                    stamp[:2] == (ctx.T, spec.bound)
                    or (p < stamp[2] and p < new_lim)
                )
                if cached is not None and compatible:
                    reused += 1
                    parts.append(cached)
                else:
                    stale.append(p)
            # A cache entry must support later loosening of the amount threshold.
            P = dict(T=ctx.T, bound=spec.bound, pushdown=True)
            n_ch = max(1, ctx.chunks // max(1, len(spec.dests)))
            for a, b in E.contiguous_runs(stale):
                for x, y in E.split_ranges(a, b, n_ch):
                    tasks.append(("record", ctx.dest_index[d], d, x, y, P))
        res = ctx.run(tasks)
        for t, x in zip(tasks, res):
            self.cache.put_range(t[2], x["p0"], x["p1"], x["residue"], sv, E.STORES[t[2]].version)
            for pid in range(x["p0"], x["p1"]):
                self.contexts[(t[2], pid)] = (ctx.T, spec.bound, new_lim)
            parts.append(x["residue"])
        residue = S.apply_spec_filter(E.concat_residues(parts), spec, ctx.dest_index)
        initial = not self.ready
        self.spec, self.res, self.T = spec, residue, ctx.T
        self.token = self._token(spec)
        self.bound = spec.bound
        self.ready = True
        return residue, S._sum_acct(res, dict(reused_partitions=reused)), dict(
            strategy="initial_incremental_view" if initial else "incremental_partition_refresh",
            maintenance="initial" if initial else "refresh",
            reused_partitions=reused,
        )


class AlwaysRerun(S.System):
    """Ablation: rerun the record-level comparison on every turn."""

    name = "always_rerun"

    def turn(self, spec, ctx):
        residue, acct, _info = S.ConvLocked().turn(spec, ctx)
        return residue, acct, dict(strategy="always_rerun", maintenance="rerun")


def session_script(k, T, dests):
    """One investigation.

    Session 0 materializes the broad reconciliation, narrows it twice, then
    changes the delay bound. Session 1 is the same question after destination
    updates have landed, then a further hour narrowing and a tighter bound.
    """
    h1 = int(T)
    h0 = h1 - G.HISTORY_HOURS
    broad = S.Spec(dests=tuple(dests), h0=h0, h1=h1, bound=G.SLA_HOURS)
    amount = S.Spec(dests=tuple(dests), h0=h0, h1=h1, bound=G.SLA_HOURS, amount_min=AMOUNT_CENTS)
    settlement = S.Spec(dests=("settlement",), h0=h0, h1=h1, bound=G.SLA_HOURS, amount_min=AMOUNT_CENTS)
    loose = S.Spec(dests=("settlement",), h0=h0, h1=h1, bound=LOOSE_BOUND_H, amount_min=AMOUNT_CENTS)
    if k == 0:
        return [
            ("t1_initial", broad, "initial_materialization"),
            ("t2_narrow_amount", amount, "follow_up_filter"),
            ("t3_narrow_dest", settlement, "follow_up_filter"),
            ("t4_delay_bound", loose, "refresh_bound"),
        ]
    hours = S.Spec(dests=("settlement",), h0=h1 - NARROW_HOURS, h1=h1, bound=LOOSE_BOUND_H, amount_min=AMOUNT_CENTS)
    tight = S.Spec(dests=("settlement",), h0=h1 - NARROW_HOURS, h1=h1, bound=G.SLA_HOURS, amount_min=AMOUNT_CENTS)
    return [
        ("t5_after_update", loose, "refresh_after_update"),
        ("t6_narrow_hours", hours, "follow_up_filter"),
        ("t7_tighter_bound", tight, "refresh_bound"),
    ]


_RES_DTYPE = np.dtype([
    ("dest", "i2"), ("cls", "i2"), ("txn_id", "i8"), ("pid", "i4"),
    ("cents", "i8"), ("service", "i4"), ("merchant", "i4"),
])


def pack_residue(res):
    """Sorted record of the whole residue, so equality is a multiset comparison."""
    n = len(res["txn_id"])
    rec = np.zeros(n, dtype=_RES_DTYPE)
    if n:
        rec["dest"] = res["dest"]
        rec["cls"] = res["cls"]
        rec["txn_id"] = res["txn_id"]
        rec["pid"] = res["pid"]
        rec["cents"] = res["cents"]
        rec["service"] = res["service"]
        rec["merchant"] = res["merchant"]
        rec.sort(order=list(_RES_DTYPE.names))
    return rec


def _before(a, b):
    for name in _RES_DTYPE.names:
        av, bv = int(a[name]), int(b[name])
        if av != bv:
            return av < bv
    return False


def compare_residues(arm, fresh):
    """Exact agreement with a fresh record-level execution of the same specification."""
    a, b = pack_residue(arm), pack_residue(fresh)
    if a.shape == b.shape and (len(a) == 0 or np.array_equal(a, b)):
        return dict(agree_fresh=True, n_result=int(len(a)), n_fresh=int(len(b)),
                    n_only_arm=0, n_only_fresh=0)
    i = j = only_a = only_b = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
        elif _before(a[i], b[j]):
            only_a += 1
            i += 1
        else:
            only_b += 1
            j += 1
    only_a += len(a) - i
    only_b += len(b) - j
    return dict(agree_fresh=False, n_result=int(len(a)), n_fresh=int(len(b)),
                n_only_arm=int(only_a), n_only_fresh=int(only_b))


def result_nbytes(res):
    return int(sum(np.asarray(v).nbytes for v in res.values()))
