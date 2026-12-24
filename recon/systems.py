"""The five systems compared in paper Section 4.3.

1 full_batch         scan-everything reference: all partitions, all columns, every turn
2 partitioned_fixed  fixed configured job (all destinations, 7-day window), partition-parallel,
                     re-run per question; analyst filters the output
3 cdc_rules          predefined rule maintained incrementally from the change log; questions
                     outside the rule need an ad-hoc run
4 conv_locked        validated specification drives pruning/pushdown, single record-level
                     strategy, no reuse
5 proposed           validated specification + adaptive strategy (record vs bucketed digest),
                     validated residue reuse keyed on snapshot versions, follow-up narrowing
"""
import time
from dataclasses import dataclass, replace
import numpy as np
from . import gen as G
from . import engine as E

DIGEST_MIN_ROWS = 250_000     # below this the planner prefers record-level comparison
DEFAULT_DEFECT_PRIOR = 0.01


@dataclass(frozen=True)
class Spec:
    dests: tuple
    h0: int
    h1: int
    bound: float = G.SLA_HOURS
    amount_min: int | None = None
    group_by: str | None = None

    def pid_range(self):
        return self.h0 * G.SHARDS, self.h1 * G.SHARDS


def apply_spec_filter(res, spec, dest_index):
    keep = np.isin(res["dest"], [dest_index[d] for d in spec.dests])
    h = res["pid"] // G.SHARDS
    keep &= (h >= spec.h0) & (h < spec.h1)
    if spec.amount_min is not None:
        keep &= (res["cents"] >= spec.amount_min) | (res["cls"] == G.UNRESOLVED)
    return E.filter_residue(res, keep)


def _ensure_index(store):
    """Point lookup by primary key (all rows with that key), using a lazily built key index."""
    if getattr(store, "_key_sorted", None) is None:
        store._key_order = np.argsort(store.cols["txn_id"], kind="stable")
        store._key_sorted = store.cols["txn_id"][store._key_order]

def _key_lookup(store, keys, cols):
    _ensure_index(store)
    lo = np.searchsorted(store._key_sorted, keys, side="left")
    hi = np.searchsorted(store._key_sorted, keys, side="right")
    idx = store._key_order[np.concatenate([np.arange(a, b) for a, b in zip(lo, hi)])] if len(keys) else np.zeros(0, np.int64)
    return {k: store.cols[k][idx] for k in cols}


# A key probe sends the txn_id and, on a miss, receives a marker of the same width.
PROBE_KEY_BYTES = 8


def _drift_keys(src, dst):
    """Find *all* source keys with a copy outside their source partition.

    A matching local copy can hide a duplicate, leaving no residue to probe.
    Stores are immutable per install. Build once per source/destination pair,
    independently of the current query. A single billing row per key is required.
    """
    if getattr(dst, "_drift_source", None) is src:
        return dst._drift_keys, 0
    _ensure_index(src)
    _ensure_index(dst)
    found = []
    if len(src._key_sorted):
        for start in range(0, len(dst._key_sorted), 262144):
            keys = dst._key_sorted[start:start + 262144]
            pos = np.minimum(np.searchsorted(src._key_sorted, keys), len(src._key_sorted)-1)
            si, di = src._key_order[pos], dst._key_order[start:start + len(keys)]
            different = ((src.cols["hour"][si] != dst.cols["hour"][di]) |
                         (src.cols["shard"][si] != dst.cols["shard"][di]))
            found.append(keys[different & (src._key_sorted[pos] == keys)])
    dst._drift_keys = np.unique(np.concatenate(found)) if found else np.zeros(0, np.int64)
    dst._drift_source = src
    return dst._drift_keys, len(src._key_sorted) + len(dst._key_sorted)


def dependency_token(dests, versions):
    """The key index can reach any partition, including a previously absent copy."""
    return tuple((name, versions[name].tobytes()) for name in ("billing", *sorted(dests)))


def drift_guard(res, spec, ctx):
    """Replace partition-local findings with a key join when another copy exists.

    A missing source row may sit in another destination partition, and an orphan
    destination row may sit on the source in another hour. Those keys are looked
    up. When the key is present on the other side, every finding for that
    destination and txn_id is dropped, including a local attribute mismatch, and
    replaced by the residue of comparing all copies of the key. A true key join
    of a local mismatch plus another copy is a single duplicate, not both classes.

    Probe byte model, charged even when every lookup misses: each probed key
    sends an 8-byte txn_id request. A key that is absent returns an 8-byte empty
    marker. A key that is present is then fetched as full records, charged
    separately as row bytes. `probe_bytes` is the request plus the empty markers.
    `key_probes` is the number of keys looked up. `rematched` is the number of
    keys present on the other side.
    """
    acct = dict(rows_transferred=0, bytes_transferred=0, remote_calls=0, rematched=0,
                probe_bytes=0, key_probes=0, empty_probes=0)
    keep = np.ones(len(res["txn_id"]), bool)
    parts = []
    src = E.STORES["billing"]
    acct.update(index_rows=0, drift_destinations=[])
    for dn in spec.dests:
        di = ctx.dest_index[dn]
        drift, scanned = _drift_keys(src, E.STORES[dn])
        acct["index_rows"] += scanned
        if len(drift):
            acct["drift_destinations"].append(dn)
        m_dest = res["dest"] == di
        m_miss = m_dest & (res["cls"] == G.MISSING)
        m_orph = m_dest & (res["cls"] == G.UNRESOLVED) & (res["service"] == -1)
        miss_k = np.unique(res["txn_id"][m_miss]) if m_miss.any() else np.zeros(0, np.int64)
        orph_k = np.unique(res["txn_id"][m_orph]) if m_orph.any() else np.zeros(0, np.int64)
        if not len(miss_k) and not len(orph_k) and not len(drift):
            continue
        d_hit = _key_lookup(E.STORES[dn], miss_k, ("txn_id",))["txn_id"]
        s_hit = _key_lookup(src, orph_k, ("txn_id",))["txn_id"]
        found_d = np.unique(d_hit) if len(d_hit) else np.zeros(0, np.int64)
        found_s = np.unique(s_hit) if len(s_hit) else np.zeros(0, np.int64)
        n_probe = int(len(miss_k) + len(orph_k))
        n_empty = int(len(np.setdiff1d(miss_k, found_d)) + len(np.setdiff1d(orph_k, found_s)))
        probe_bytes = PROBE_KEY_BYTES * n_probe + PROBE_KEY_BYTES * n_empty
        acct["key_probes"] += n_probe
        acct["empty_probes"] += n_empty
        acct["probe_bytes"] += probe_bytes
        acct["bytes_transferred"] += probe_bytes
        acct["remote_calls"] += 2
        K = np.union1d(drift, np.union1d(found_d, found_s))
        if not len(K):
            continue
        s = _key_lookup(src, K, E.SRC_COLS)
        d = _key_lookup(E.STORES[dn], K, E.DST_COLS)
        r, _ = E.compare_rows(s, d, E.TF[dn], di, ctx.T, spec.bound, spec.amount_min)
        parts.append(apply_spec_filter(r, spec, ctx.dest_index))
        keep &= ~(m_dest & np.isin(res["txn_id"], K))
        acct["rematched"] += int(len(K))
        acct["rows_transferred"] += len(s["txn_id"]) + len(d["txn_id"])
        acct["bytes_transferred"] += len(s["txn_id"]) * E.SRC_REC_W + len(d["txn_id"]) * E.DST_REC_W
        acct["remote_calls"] += 2
    if not parts:
        return res, acct
    return E.concat_residues([E.filter_residue(res, keep)] + parts), acct


def is_refinement(new, old):
    return (old is not None and set(new.dests) <= set(old.dests) and new.h0 >= old.h0 and new.h1 <= old.h1
            and new.bound == old.bound
            and (old.amount_min is None or (new.amount_min is not None and new.amount_min >= old.amount_min)))


def hour_aligned(spec):
    """Hour bounds must be Python or NumPy integers. A float, even 10.0, is refused."""
    def aligned(value):
        if isinstance(value, bool):
            return False
        return isinstance(value, (int, np.integer))
    return aligned(spec.h0) and aligned(spec.h1)


def snapshot_token(dests, p0, p1):
    """Bytes of the billing and destination partition versions on [p0, p1)."""
    parts = [E.STORES["billing"].version[p0:p1].tobytes()]
    for name in sorted(dests):
        parts.append(name.encode() + b"\0" + E.STORES[name].version[p0:p1].tobytes())
    return b"\0".join(parts)


class Ctx:
    """Per-snapshot execution context handed to every system."""

    def __init__(self, pool, workers, T, workload, chunks_per_worker=4):
        self.pool, self.workers, self.T, self.W = pool, workers, T, workload
        self.chunks = workers * chunks_per_worker
        self.dest_index = {d: i for i, d in enumerate(workload.dest_names())}

    def run(self, tasks):
        if not tasks:
            return []
        return self.pool.map(E.run_task, tasks, chunksize=1)


def _range_tasks(kind, dests, p0, p1, n_chunks, params, dest_index):
    out = []
    per = max(1, n_chunks // max(1, len(dests)))
    for d in dests:
        for a, b in E.split_ranges(p0, p1, per):
            out.append((kind, dest_index[d], d, a, b, params))
    return out


def _sum_acct(results, extra=None):
    tot = dict(rows_scanned=0, rows_transferred=0, bytes_transferred=0, digest_bytes=0, remote_calls=0,
               digest_partitions=0, digest_clean_partitions=0, record_partitions=0, cpu_s=0.0, work_bytes_peak=0,
               reused_partitions=0)
    for r in results:
        for k, v in r["acct"].items():
            if k == "work_bytes":
                tot["work_bytes_peak"] = max(tot["work_bytes_peak"], v)
            else:
                tot[k] += v
    if extra:
        for k, v in extra.items():
            tot[k] = tot.get(k, 0) + v
    return tot


def _zero_acct():
    return _sum_acct([])


class System:
    name = "base"

    def reset(self):
        pass

    def turn(self, spec, ctx):
        raise NotImplementedError


class FullBatch(System):
    name = "full_batch"

    def turn(self, spec, ctx):
        n_pid_present = int(np.ceil(ctx.T)) * G.SHARDS
        P = dict(T=ctx.T, bound=spec.bound, pushdown=False)
        res = ctx.run(_range_tasks("record", ctx.W.dest_names(), 0, n_pid_present, ctx.chunks, P, ctx.dest_index))
        r = E.concat_residues([x["residue"] for x in res])
        return apply_spec_filter(r, spec, ctx.dest_index), _sum_acct(res), dict(strategy="full_scan")


class PartitionedFixed(System):
    name = "partitioned_fixed"

    def turn(self, spec, ctx):
        h1 = int(ctx.T)
        p0, p1 = max(0, (h1 - G.HISTORY_HOURS) * G.SHARDS), h1 * G.SHARDS
        P = dict(T=ctx.T, bound=spec.bound, pushdown=True)
        res = ctx.run(_range_tasks("record", ctx.W.dest_names(), p0, p1, ctx.chunks, P, ctx.dest_index))
        r = E.concat_residues([x["residue"] for x in res])
        return apply_spec_filter(r, spec, ctx.dest_index), _sum_acct(res), dict(strategy="fixed_partitioned")


class ConvLocked(System):
    name = "conv_locked"

    def turn(self, spec, ctx):
        p0, p1 = spec.pid_range()
        P = dict(T=ctx.T, bound=spec.bound, pushdown=True, amount_min=spec.amount_min)
        res = ctx.run(_range_tasks("record", list(spec.dests), p0, p1, ctx.chunks, P, ctx.dest_index))
        r = E.concat_residues([x["residue"] for x in res])
        return apply_spec_filter(r, spec, ctx.dest_index), _sum_acct(res), dict(strategy="locked_record")


class _PartitionCache:
    """Validated per-(dest, partition) residues, valid only for unchanged snapshot versions."""

    def __init__(self):
        self.entries = {}

    def get(self, d, pid, sv, dv):
        e = self.entries.get((d, pid))
        if e is not None and e[0] == sv and e[1] == dv:
            return e[2]
        return None

    def put_range(self, d, p0, p1, residue, sv, dv):
        pids = residue["pid"]
        order = np.argsort(pids, kind="stable")
        sp = pids[order]
        for p in range(p0, p1):
            a, b = np.searchsorted(sp, p), np.searchsorted(sp, p, side="right")
            sl = order[a:b]
            self.entries[(d, p)] = (sv[p], dv[p], {k: v[sl] for k, v in residue.items()})


def _closed_pid_limit(T, bound):
    """Partitions with pid < limit hold only events at least `bound` hours old."""
    return int(np.floor(T - bound)) * G.SHARDS


class CDCRules(System):
    name = "cdc_rules"

    def reset(self):
        self.cache = _PartitionCache()
        self.refreshed_T = None
        self.open_residue = None

    def turn(self, spec, ctx):
        if spec.bound != G.SLA_HOURS:
            # outside the predefined rule: an ad-hoc partitioned job
            out = ConvLocked().turn(spec, ctx)
            return out[0], out[1], dict(strategy="adhoc_outside_rule")
        acct = _zero_acct()
        strategy = "serve_from_rule_residue"
        if self.refreshed_T != ctx.T:
            strategy = "cdc_refresh"
            h1 = int(ctx.T)
            p0, p1 = max(0, (h1 - G.HISTORY_HOURS) * G.SHARDS), h1 * G.SHARDS
            lim = _closed_pid_limit(ctx.T, G.SLA_HOURS)
            sv, dvs = E.STORES["billing"].version, {d: E.STORES[d].version for d in ctx.W.dest_names()}
            tasks, reused, parts = [], 0, []
            P = dict(T=ctx.T, bound=G.SLA_HOURS, pushdown=True)
            for d in ctx.W.dest_names():
                stale = []
                for p in range(p0, min(p1, lim)):
                    r = self.cache.get(d, p, sv[p], dvs[d][p])
                    if r is None:
                        stale.append(p)
                    else:
                        reused += 1
                        parts.append(r)
                for a, b in E.contiguous_runs(stale):
                    for x, y in E.split_ranges(a, b, max(1, ctx.chunks // len(ctx.W.dest_names()))):
                        tasks.append(("record", ctx.dest_index[d], d, x, y, P))
                for x, y in E.split_ranges(max(p0, lim), p1, max(1, ctx.workers // 2)):
                    tasks.append(("record", ctx.dest_index[d], d, x, y, P))
            res = ctx.run(tasks)
            open_parts = []
            for t, x in zip(tasks, res):
                if x["p1"] <= lim:
                    self.cache.put_range(t[2], x["p0"], x["p1"], x["residue"], sv, dvs[t[2]])
                    parts.append(x["residue"])
                else:
                    open_parts.append(x["residue"])
            self.rule_residue = E.concat_residues(parts + open_parts)
            self.refreshed_T = ctx.T
            acct = _sum_acct(res, dict(reused_partitions=reused))
        return apply_spec_filter(self.rule_residue, spec, ctx.dest_index), acct, dict(strategy=strategy)


class Proposed(System):
    name = "proposed"

    def __init__(self, digest_mode="adaptive", *, guard=True):
        self.guard = guard
        self.digest_mode = digest_mode          # adaptive | always | never
        if digest_mode != "adaptive":
            self.name = f"proposed_digest_{digest_mode}"
        self.reset()

    def reset(self):
        self.cache = _PartitionCache()
        self.last_spec, self.last_res, self.last_T = None, None, None
        self.last_token = None
        self.defect_rate = {}

    def _snapshot_current(self):
        if self.last_token is None or self.last_spec is None:
            return False
        return self._dependencies(self.last_spec) == self.last_token

    def _remember_snapshot(self, spec):
        self.last_token = self._dependencies(spec)

    @staticmethod
    def _dependencies(spec):
        return dependency_token(spec.dests, {k: v.version for k, v in E.STORES.items()})

    def _bucket_size(self, d):
        p = max(self.defect_rate.get(d, DEFAULT_DEFECT_PRIOR), 1e-5)
        s = np.sqrt(2 * E.DIGEST_W / (p * (E.SRC_REC_W + E.DST_REC_W)))
        return float(np.clip(s, 4, 4096))

    def turn(self, spec, ctx):
        if not hour_aligned(spec):
            # A partial-hour cut cannot be applied by dropping whole partition hours.
            return E._empty_residue(), _zero_acct(), dict(strategy="unsupported", reason="non-hour-aligned boundary")

        # T equality is not a snapshot identity: versions must match the cached residue.
        if self.last_T == ctx.T and is_refinement(spec, self.last_spec) and self._snapshot_current():
            r = apply_spec_filter(self.last_res, spec, ctx.dest_index)
            self.last_spec, self.last_res = spec, r
            self._remember_snapshot(spec)
            return r, _zero_acct(), dict(strategy="narrow_prior_residue")

        p0, p1 = spec.pid_range()
        lim = _closed_pid_limit(ctx.T, spec.bound)
        src = E.STORES["billing"]
        sv = src.version
        scope_rows = src.rows(p0, p1) * len(spec.dests)
        use_digest = {"always": True, "never": False}.get(self.digest_mode, scope_rows >= DIGEST_MIN_ROWS)
        tasks, parts, reused = [], [], 0
        reused_pids, invalidated_pids = [], []
        for d in spec.dests:
            dv = E.STORES[d].version
            stale = []
            for p in range(p0, min(p1, lim)):
                r = self.cache.get(d, p, sv[p], dv[p])
                if r is None:
                    stale.append(p)
                else:
                    reused += 1
                    reused_pids.append(int(p))
                    parts.append(r)
            invalidated_pids.extend(int(p) for p in stale)
            P_closed = dict(T=ctx.T, bound=spec.bound, pushdown=True, bucket_size=self._bucket_size(d))
            kind = "digest" if use_digest else "record"
            n_ch = max(1, ctx.chunks // len(spec.dests))
            for a, b in E.contiguous_runs(stale):
                for x, y in E.split_ranges(a, b, n_ch):
                    tasks.append((kind, ctx.dest_index[d], d, x, y, P_closed))
            P_open = dict(T=ctx.T, bound=spec.bound, pushdown=True)
            for x, y in E.split_ranges(max(p0, lim), p1, max(1, ctx.workers // 2)):
                tasks.append(("record", ctx.dest_index[d], d, x, y, P_open))
        res = ctx.run(tasks)
        for t, x in zip(tasks, res):
            if x["p1"] <= lim:
                self.cache.put_range(t[2], x["p0"], x["p1"], x["residue"], sv, E.STORES[t[2]].version)
            parts.append(x["residue"])
        r = E.concat_residues(parts)
        # planner input for the next bucket-size choice: observed defect rate per destination
        n_src = max(1, src.rows(p0, p1))
        for d in spec.dests:
            self.defect_rate[d] = float(np.count_nonzero(r["dest"] == ctx.dest_index[d])) / (0.85 * n_src)
        r = apply_spec_filter(r, spec, ctx.dest_index)
        # Partition-local compare misses a destination row that lives in another partition.
        # Repair those keys before the residue is cached as last_res. Probe bytes are
        # charged even when the lookup finds nothing (request + empty response).
        t_guard = time.perf_counter()
        if self.guard:
            r, gacct = drift_guard(r, spec, ctx)
        else:  # only for the adversarial off/on ablation
            gacct = dict(drift_destinations=[], index_rows=0, rows_transferred=0,
                         bytes_transferred=0, remote_calls=0, probe_bytes=0,
                         key_probes=0, rematched=0)
        # A partition slice can include a match against a different partition.
        # Do not retain such pre-guard slices after a moved copy disappears.
        if gacct["drift_destinations"]:
            self.cache.entries = {k: v for k, v in self.cache.entries.items()
                                  if k[0] not in gacct["drift_destinations"]}
        guard_s = time.perf_counter() - t_guard
        self.last_spec, self.last_res, self.last_T = spec, r, ctx.T
        self._remember_snapshot(spec)
        strat = ("digest" if use_digest else "record") + ("+reuse" if reused else "")
        extra = dict(
            reused_partitions=reused,
            index_rows=gacct["index_rows"],
            rows_transferred=gacct["rows_transferred"],
            bytes_transferred=gacct["bytes_transferred"],
            remote_calls=gacct["remote_calls"],
            probe_bytes=gacct["probe_bytes"],
            key_probes=gacct["key_probes"],
        )
        return r, _sum_acct(res, extra), dict(
            strategy=strat, reused_pids=reused_pids, invalidated_pids=invalidated_pids,
            key_rematched=int(gacct["rematched"]), key_probes=int(gacct["key_probes"]),
            probe_bytes=int(gacct["probe_bytes"]), guard_s=guard_s,
        )


def all_systems():
    return [FullBatch(), PartitionedFixed(), CDCRules(), ConvLocked(), Proposed()]
