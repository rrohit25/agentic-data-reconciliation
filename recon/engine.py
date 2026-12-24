"""Connectors, comparison, classification, and partition-parallel workers (paper 3.3-3.5).

Stores live in module globals so forked workers read them copy-on-write. Every read is
accounted for: rows scanned locally at a source, rows/bytes transferred to the engine,
digest bytes exchanged, and remote calls. Transfer time is modelled from those counts
because all "systems" share one machine in this harness.
"""
import time
import numpy as np
from . import gen as G

STORES = {}
TF = {}

SRC_FULL_W = 38      # all billing columns
DST_FULL_W = 39      # all destination columns
SRC_REC_W = 32       # txn_id, amount, currency, state, merchant, service, event_ts
SRC_KEY_W = 8        # key-only transfer for ineligible rows (semi-join)
DST_REC_W = 23       # txn_id, amount, currency, state, merchant
DIGEST_W = 12        # per bucket per side: 2x uint32 sums + uint32 count

SRC_COLS = ("txn_id", "amount", "currency", "state", "merchant", "service", "shard", "hour", "event_ts")
DST_COLS = ("txn_id", "amount", "currency", "state", "merchant", "shard", "hour")


class Store:
    def __init__(self, name, cols, n_pid):
        pid = cols["hour"].astype(np.int64) * G.SHARDS + cols["shard"]
        order = np.argsort(pid, kind="stable")
        self.name = name
        self.cols = {k: v[order] for k, v in cols.items()}
        self.offsets = np.searchsorted(pid[order], np.arange(n_pid + 1))
        self.version = np.zeros(n_pid, np.int64)

    def rows(self, p0, p1):
        return int(self.offsets[p1] - self.offsets[p0])

    def slice(self, p0, p1, cols):
        s = slice(self.offsets[p0], self.offsets[p1])
        return {k: self.cols[k][s] for k in cols}


def install(snapshot, n_pid, prev=None, changed=None):
    STORES.clear()
    for name, cols in snapshot.items():
        st = Store(name, cols, n_pid)
        if prev is not None:
            st.version = prev[name].version.copy()
            if changed is not None and len(changed[name]):
                st.version[changed[name]] += 1
        STORES[name] = st
    return STORES


def canon_amount(amount, tf):
    c = np.rint(amount * 100).astype(np.int64) if tf["unit"] == "dollars" else amount.astype(np.int64)
    return c * tf["sign"]


def _empty_residue():
    return dict(txn_id=np.zeros(0, np.int64), cls=np.zeros(0, np.int8), dest=np.zeros(0, np.int8),
                cents=np.zeros(0, np.int64), service=np.zeros(0, np.int16), merchant=np.zeros(0, np.int32),
                pid=np.zeros(0, np.int32))


def concat_residues(parts):
    parts = [p for p in parts if p is not None and len(p["txn_id"])]
    if not parts:
        return _empty_residue()
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def filter_residue(r, keep):
    return {k: v[keep] for k, v in r.items()}


def compare_rows(s, d, tf, dest_idx, T, bound, amount_min=None):
    """Record-level comparison of a source and destination slice. Returns (residue, waiting)."""
    n = len(s["txn_id"])
    s_c = np.rint(s["amount"] * 100).astype(np.int64)
    elig = s["state"] == G.COMPLETED
    if amount_min is not None:
        elig &= s_c >= amount_min
    dt = d["txn_id"]
    order = np.argsort(s["txn_id"], kind="stable")
    ss = s["txn_id"][order]
    if n:
        pos = np.minimum(np.searchsorted(ss, dt), n - 1)
        matched = ss[pos] == dt
    else:
        pos = np.zeros(len(dt), np.int64)
        matched = np.zeros(len(dt), bool)
    didx = np.nonzero(matched)[0]
    sidx = order[pos[matched]]
    cnt = np.bincount(sidx, minlength=n)
    first = np.full(n, -1, np.int64)
    first[sidx[::-1]] = didx[::-1]

    cls = np.zeros(n, np.int8)
    absent = elig & (cnt == 0)
    closed = s["event_ts"] + bound <= T
    cls[absent & closed] = G.MISSING
    waiting = int(np.count_nonzero(absent & ~closed))
    cls[elig & (cnt > 1)] = G.DUPLICATE
    one = elig & (cnt == 1)
    if one.any():
        j = first[one]
        sc = s_c[one]
        dc = canon_amount(d["amount"][j], tf)
        dst_state = d["state"][j].astype(np.int16) - tf["state_base"]
        st_diff = dst_state != s["state"][one]
        pred = np.isin(dst_state, G.PRED_COMPLETED)
        amt_diff = dc != sc
        tf_amt = amt_diff & ((dc == sc * 100) | (dc * 100 == sc) | (dc == -sc))
        attr = (amt_diff & ~tf_amt) | (d["currency"][j] != s["currency"][one]) | (d["merchant"][j] != s["merchant"][one])
        c1 = np.zeros(len(j), np.int8)
        c1[attr] = G.ATTR_MISMATCH
        c1[tf_amt] = G.BAD_TRANSFORM
        c1[st_diff & ~pred] = G.BAD_TRANSFORM
        c1[st_diff & pred] = G.INCOMPLETE
        cls[one] = c1
    # destination rows tied to an ineligible-state source row are unexplained
    bad_state = np.zeros(n, bool)
    if len(sidx):
        bad_state[sidx[s["state"][sidx] != G.COMPLETED]] = True
    cls[bad_state] = G.UNRESOLVED

    hit = np.nonzero(cls != 0)[0]
    pid = (s["hour"][hit].astype(np.int64) * G.SHARDS + s["shard"][hit]).astype(np.int32)
    res = dict(txn_id=s["txn_id"][hit], cls=cls[hit], dest=np.full(len(hit), dest_idx, np.int8),
               cents=s_c[hit], service=s["service"][hit], merchant=s["merchant"][hit], pid=pid)
    orphan = np.nonzero(~matched)[0]
    if len(orphan):
        o = dict(txn_id=dt[orphan], cls=np.full(len(orphan), G.UNRESOLVED, np.int8),
                 dest=np.full(len(orphan), dest_idx, np.int8), cents=canon_amount(d["amount"][orphan], tf),
                 service=np.full(len(orphan), -1, np.int16), merchant=d["merchant"][orphan],
                 pid=(d["hour"][orphan].astype(np.int64) * G.SHARDS + d["shard"][orphan]).astype(np.int32))
        res = concat_residues([res, o])
    return res, waiting


def _tuple_hash(txn, cents, cur, state, merchant):
    h = G.mix64(txn.astype(np.uint64))
    h = G.mix64(h ^ cents.astype(np.int64).view(np.uint64))
    h = G.mix64(h ^ ((cur.astype(np.uint64) << np.uint64(16)) | state.astype(np.int64).astype(np.uint64)))
    return G.mix64(h ^ merchant.astype(np.uint64))


def _bucket_of(txn, pid, b_per_pid, b_off, p0):
    loc = pid - p0
    return b_off[loc] + (G.mix64(txn.astype(np.uint64) ^ np.uint64(0x5DEECE66D)) % b_per_pid[loc].astype(np.uint64)).astype(np.int64)


def _digest(bucket, h, n_buckets):
    lo = (h & np.uint64(0xFFFFFFFF)).astype(np.float64)
    hi = (h >> np.uint64(32)).astype(np.float64)
    s_lo = np.mod(np.bincount(bucket, weights=lo, minlength=n_buckets), 2.0 ** 32)
    s_hi = np.mod(np.bincount(bucket, weights=hi, minlength=n_buckets), 2.0 ** 32)
    cnt = np.bincount(bucket, minlength=n_buckets)
    return s_lo, s_hi, cnt


def run_task(task):
    """Worker entry point. task = (kind, dest_idx, dest_name, p0, p1, params)."""
    kind, di, dname, p0, p1, P = task
    c0 = time.process_time()
    src, dst = STORES["billing"], STORES[dname]
    tf = TF[dname]
    T, bound, amin = P["T"], P["bound"], P.get("amount_min")
    acct = dict(rows_scanned=0, rows_transferred=0, bytes_transferred=0, digest_bytes=0, remote_calls=0,
                digest_partitions=0, digest_clean_partitions=0, record_partitions=0)
    S = src.slice(p0, p1, SRC_COLS)
    D = dst.slice(p0, p1, DST_COLS)
    ns, nd = len(S["txn_id"]), len(D["txn_id"])
    work_bytes = sum(v.nbytes for v in S.values()) + sum(v.nbytes for v in D.values())
    acct["rows_scanned"] = ns + nd
    n_parts = p1 - p0

    if kind == "record":
        res, waiting = compare_rows(S, D, tf, di, T, bound, amin)
        if P.get("pushdown", True):
            s_c = np.rint(S["amount"] * 100).astype(np.int64)
            e = S["state"] == G.COMPLETED
            if amin is not None:
                e &= s_c >= amin
            ne = int(np.count_nonzero(e))
            acct["bytes_transferred"] = ne * SRC_REC_W + (ns - ne) * SRC_KEY_W + nd * DST_REC_W
        else:
            acct["bytes_transferred"] = ns * SRC_FULL_W + nd * DST_FULL_W
        acct["rows_transferred"] = ns + nd
        acct["remote_calls"] = 2 * n_parts
        acct["record_partitions"] = n_parts

    elif kind == "digest":
        s_bucket_size = P["bucket_size"]
        n_src_pid = np.diff(src.offsets[p0:p1 + 1])
        b_per = np.maximum(1, np.ceil(n_src_pid / s_bucket_size)).astype(np.int64)
        b_off = np.concatenate([[0], np.cumsum(b_per)[:-1]])
        nb = int(b_per.sum())
        s_pid = S["hour"].astype(np.int64) * G.SHARDS + S["shard"]
        d_pid = D["hour"].astype(np.int64) * G.SHARDS + D["shard"]
        s_c = np.rint(S["amount"] * 100).astype(np.int64)
        e = S["state"] == G.COMPLETED
        # Compare whole buckets. A source threshold cannot discard an orphan
        # or suppress a destination whose amount was mistransformed.
        # Apply the requested threshold in compare_rows after mismatch detection.
        sb = _bucket_of(S["txn_id"], s_pid, b_per, b_off, p0)
        db = _bucket_of(D["txn_id"], d_pid, b_per, b_off, p0)
        hs = _tuple_hash(S["txn_id"][e], s_c[e], S["currency"][e], S["state"][e], S["merchant"][e])
        d_c = canon_amount(D["amount"], tf)
        d_st = D["state"].astype(np.int16) - tf["state_base"]
        de = np.ones(nd, bool)
        hd = _tuple_hash(D["txn_id"][de], d_c[de], D["currency"][de], d_st[de], D["merchant"][de])
        ds_ = _digest(sb[e], hs, nb)
        dd_ = _digest(db[de], hd, nb)
        bad = (ds_[0] != dd_[0]) | (ds_[1] != dd_[1]) | (ds_[2] != dd_[2])
        acct["digest_bytes"] = 2 * nb * DIGEST_W
        acct["remote_calls"] = 2 * n_parts
        bad_pid = np.zeros(n_parts, bool)
        bucket_pid = np.repeat(np.arange(n_parts), b_per)
        bad_pid[bucket_pid[bad]] = True
        acct["digest_partitions"] = n_parts
        acct["digest_clean_partitions"] = int(n_parts - bad_pid.sum())
        if bad.any():
            fs = bad[sb]
            fd = bad[db]
            S2 = {k: v[fs] for k, v in S.items()}
            D2 = {k: v[fd] for k, v in D.items()}
            res, waiting = compare_rows(S2, D2, tf, di, T, bound, amin)
            nfs, nfd = int(fs.sum()), int(fd.sum())
            e2 = e[fs]
            ne = int(e2.sum())
            acct["rows_scanned"] += nfs + nfd
            acct["rows_transferred"] = nfs + nfd
            acct["bytes_transferred"] = ne * SRC_REC_W + (nfs - ne) * SRC_KEY_W + nfd * DST_REC_W
            acct["remote_calls"] += 2 * int(bad_pid.sum())
        else:
            res, waiting = _empty_residue(), 0
    else:
        raise ValueError(kind)

    acct["cpu_s"] = time.process_time() - c0
    acct["work_bytes"] = work_bytes
    return dict(dest=di, p0=p0, p1=p1, residue=res, waiting=waiting, acct=acct)


def split_ranges(p0, p1, n_chunks):
    """Split [p0, p1) into roughly equal contiguous chunks."""
    n = p1 - p0
    if n <= 0:
        return []
    k = max(1, min(n, n_chunks))
    edges = np.linspace(p0, p1, k + 1).round().astype(int)
    return [(int(a), int(b)) for a, b in zip(edges[:-1], edges[1:]) if b > a]


def contiguous_runs(pids):
    """Turn a sorted array of partition ids into [start, end) runs."""
    if len(pids) == 0:
        return []
    pids = np.asarray(pids)
    br = np.nonzero(np.diff(pids) != 1)[0]
    starts = np.concatenate([[pids[0]], pids[br + 1]])
    ends = np.concatenate([pids[br] + 1, [pids[-1] + 1]])
    return list(zip(starts.tolist(), ends.tolist()))
