"""Workload generator with planted discrepancies (paper Section 4.1, 4.2, 4.6).

Every source row is generated clean, then per-destination cohorts are edited so the
residue is known. Ground truth at any snapshot time T is a pure function of the
generator metadata, so it never depends on the engine being scored.
"""
from dataclasses import dataclass, field
import numpy as np

HISTORY_HOURS = 168          # 7-day reconciliation window
SHARDS = 8                   # ingestion shards per hour
SLA_HOURS = 6.0              # permitted asynchronous processing interval (catalog value)
TXN_BASE = 1_000_000_000

COMPLETED, PENDING, FAILED, REFUNDED, AUTHORIZED = 0, 1, 2, 3, 4
PRED_COMPLETED = (PENDING, AUTHORIZED)      # lifecycle predecessors of COMPLETED

WAITING = -1
NONE, MISSING, DUPLICATE, BAD_TRANSFORM, ATTR_MISMATCH, INCOMPLETE, UNRESOLVED = range(7)
CLASS_NAMES = {MISSING: "missing", DUPLICATE: "duplicate", BAD_TRANSFORM: "incorrect_transformation",
               ATTR_MISMATCH: "attribute_mismatch", INCOMPLETE: "incomplete_processing",
               UNRESOLVED: "unresolved"}

# Destination catalog: each system stores the same business fact differently.
DEST_CATALOG = [
    dict(name="settlement", unit="cents", sign=1, state_base=10),
    dict(name="ledger", unit="dollars", sign=-1, state_base=20),
    dict(name="warehouse", unit="cents", sign=1, state_base=30),
    dict(name="payment_events", unit="cents", sign=1, state_base=40),
    dict(name="accounting", unit="dollars", sign=1, state_base=50),
    dict(name="risk", unit="cents", sign=1, state_base=60),
    dict(name="reporting", unit="dollars", sign=1, state_base=70),
    dict(name="audit", unit="cents", sign=-1, state_base=80),
    dict(name="treasury", unit="dollars", sign=1, state_base=90),
]

DEFAULT_RATES = dict(
    missing_isolated=0.002,
    duplicate=0.001,
    bad_transform=0.001,
    attr_mismatch=0.001,
    out_of_order=0.0005,
    delayed_inside=0.003,
    delayed_beyond=0.001,
    repair_fraction=0.10,     # fraction of isolated missing rows repaired during the sessions
    partition_drift=0.0,      # adversarial: clean destination rows stored under a shifted event hour
    lag_sigma=None,           # robustness: on-time lag ~ lognormal(ln 0.7 h, sigma), not capped at the SLA
)


def mix64(x):
    x = np.asarray(x).astype(np.uint64)
    x = x ^ (x >> np.uint64(30))
    x = x * np.uint64(0xBF58476D1CE4E5B9)
    x = x ^ (x >> np.uint64(27))
    x = x * np.uint64(0x94D049BB133111EB)
    x = x ^ (x >> np.uint64(31))
    return x


def hour_intensity(n_hours, rng):
    h = np.arange(n_hours)
    hod, day = h % 24, h // 24
    weekday = (day % 7) < 5
    w = np.where((hod >= 9) & (hod < 18), np.where(weekday, 4.0, 1.5), np.where((hod >= 6) & (hod < 22), 1.0, 0.4))
    bursts = rng.random(n_hours) < 0.05
    w = w * np.where(bursts, 3.0, 1.0)
    return w / w.sum()


@dataclass
class DestTruth:
    name: str
    tf: dict
    arrival: np.ndarray          # float64 per source row; inf = never arrives
    label: np.ndarray            # int8 planted label per source row
    dup: np.ndarray              # bool per source row
    cluster: np.ndarray          # bool per source row (member of a failed ingestion partition)
    o_idx: np.ndarray            # override indices (sorted)
    o_cents: np.ndarray
    o_cur: np.ndarray
    o_state: np.ndarray
    cluster_pids: np.ndarray
    drift: np.ndarray | None = None   # int8 hour offset per source row in this destination's partitioning


@dataclass
class Workload:
    n: int
    n_hours: int
    t0: float
    src: dict
    src_cents: np.ndarray
    eligible: np.ndarray
    dests: list = field(default_factory=list)

    @property
    def n_pid(self):
        return self.n_hours * SHARDS

    def dest_names(self):
        return [d.name for d in self.dests]

    # ---------- snapshot materialisation (not timed: this is "the world") ----------
    def build_snapshot(self, T):
        src_mask = self.src["hour"] < T
        src = {k: v[src_mask] for k, v in self.src.items()}
        out = {"billing": src}
        for d in self.dests:
            present = self.eligible & (d.arrival <= T)
            idx = np.nonzero(present)[0]
            cents = self.src_cents[idx].copy()
            cur = self.src["currency"][idx].copy()
            state = np.full(len(idx), COMPLETED, np.int16)
            pos = np.searchsorted(idx, d.o_idx)
            pos_c = np.minimum(pos, max(len(idx) - 1, 0))
            ok = (len(idx) > 0) & (idx[pos_c] == d.o_idx) if len(idx) else np.zeros(len(d.o_idx), bool)
            cents[pos_c[ok]] = d.o_cents[ok]
            cur[pos_c[ok]] = d.o_cur[ok]
            state[pos_c[ok]] = d.o_state[ok]
            dup_rows = d.dup[idx]
            rep = np.where(dup_rows, 2, 1)
            sel = np.repeat(np.arange(len(idx)), rep)
            idx_r, cents, cur, state = idx[sel], cents[sel], cur[sel], state[sel]
            stored = cents * d.tf["sign"]
            amount = (stored / 100.0) if d.tf["unit"] == "dollars" else stored.astype(np.int64)
            out[d.name] = dict(
                txn_id=self.src["txn_id"][idx_r],
                amount=amount,
                currency=cur.astype(np.int8),
                state=(state + d.tf["state_base"]).astype(np.int16),
                merchant=self.src["merchant"][idx_r],
                service=self.src["service"][idx_r],
                shard=self.src["shard"][idx_r],
                hour=self.src["hour"][idx_r] if d.drift is None else (self.src["hour"][idx_r] + d.drift[idx_r]).astype(np.int32),
                event_ts=self.src["event_ts"][idx_r],
            )
        return out

    def changed_pids(self, T_prev, T):
        """CDC log: partitions with any insert in (T_prev, T]. Per system."""
        pid_all = self.src["hour"].astype(np.int64) * SHARDS + self.src["shard"]
        ch = {"billing": np.unique(pid_all[(self.src["hour"] >= T_prev) & (self.src["hour"] < T)])}
        for d in self.dests:
            m = self.eligible & (d.arrival > T_prev) & (d.arrival <= T)
            p = pid_all if d.drift is None else (self.src["hour"].astype(np.int64) + d.drift) * SHARDS + self.src["shard"]
            ch[d.name] = np.unique(p[m])
        return ch

    # ---------- ground truth ----------
    def truth_labels(self, d, T, bound):
        present = d.arrival <= T
        closed = self.src["event_ts"] + bound <= T
        lab = np.where(present, np.where(d.label == MISSING, NONE, d.label),
                       np.where(closed, MISSING, WAITING)).astype(np.int8)
        lab[~self.eligible | (self.src["hour"] >= T)] = NONE
        return lab


def generate(n, n_dests, seed=7, sessions=6, rates=None):
    rng = np.random.default_rng(seed)
    n_hours = HISTORY_HOURS + sessions
    hour = rng.choice(n_hours, size=n, p=hour_intensity(n_hours, rng)).astype(np.int32)
    merchant = ((rng.zipf(1.3, size=n) - 1) % 20000).astype(np.int32)
    cents = np.maximum(100, np.rint(rng.lognormal(np.log(5000), 1.3, size=n))).astype(np.int64)
    currency = rng.choice(3, size=n, p=[0.9, 0.07, 0.03]).astype(np.int8)
    state = rng.choice([COMPLETED, PENDING, AUTHORIZED, FAILED, REFUNDED], size=n,
                       p=[0.85, 0.04, 0.01, 0.06, 0.04]).astype(np.int8)
    event_ts = hour + rng.random(n)
    return plant(event_ts, merchant, (merchant % 12).astype(np.int16), cents, currency, state,
                 n_dests, rng, sessions, rates)


def from_source(path, n_dests, seed=7, sessions=6, rates=None):
    """Plant destinations over an external source table saved by recon.external (npz)."""
    z = np.load(path)
    rng = np.random.default_rng(seed)
    return plant(z["event_ts"], z["merchant"], z["service"], z["cents"], z["currency"], z["state"],
                 n_dests, rng, sessions, rates)


def plant(event_ts, merchant, service, cents, currency, state, n_dests, rng, sessions, rates):
    rates = dict(DEFAULT_RATES, **(rates or {}))
    n = len(event_ts)
    n_hours = HISTORY_HOURS + sessions
    t0 = float(HISTORY_HOURS)
    hour = np.floor(event_ts).astype(np.int32)
    merchant = merchant.astype(np.int32)
    cents = cents.astype(np.int64)
    currency = currency.astype(np.int8)
    shard = (mix64(merchant) % np.uint64(SHARDS)).astype(np.int16)
    src = dict(txn_id=TXN_BASE + np.arange(n, dtype=np.int64), amount=cents / 100.0, currency=currency.astype(np.int8),
               state=state.astype(np.int8), merchant=merchant, service=service.astype(np.int16), shard=shard,
               hour=hour, event_ts=event_ts.astype(np.float64))
    eligible = src["state"] == COMPLETED
    pid_all = hour.astype(np.int64) * SHARDS + shard

    W = Workload(n=n, n_hours=n_hours, t0=t0, src=src, src_cents=cents.astype(np.int64), eligible=eligible)
    elig_idx = np.nonzero(eligible)[0]
    n_e = len(elig_idx)

    for di in range(n_dests):
        tf = DEST_CATALOG[di]
        if rates["lag_sigma"] is None:
            lag = np.minimum(rng.exponential(0.7, size=n), SLA_HOURS - 0.05)
        else:
            lag = rng.lognormal(np.log(0.7), rates["lag_sigma"], size=n)
        arrival = np.where(eligible, event_ts + lag, np.inf)
        label = np.zeros(n, np.int8)
        dup = np.zeros(n, bool)
        cluster = np.zeros(n, bool)

        # shared-cause clusters: whole ingestion partitions fail (closed hours only)
        n_iso = int(rates["missing_isolated"] * n_e)
        cand_pids = rng.permutation(np.arange(12 * SHARDS, (HISTORY_HOURS - 18) * SHARDS))
        pid_counts = np.bincount(pid_all[eligible], minlength=n_hours * SHARDS)
        chosen, tot = [], 0
        for p in cand_pids:
            if tot >= n_iso:
                break
            if 0 < pid_counts[p] <= max(4 * n_iso // 3, 8):
                chosen.append(p)
                tot += pid_counts[p]
        cluster_pids = np.array(sorted(chosen), dtype=np.int64)
        cmask = eligible & np.isin(pid_all, cluster_pids)
        cluster[cmask] = True
        arrival[cmask] = np.inf
        label[cmask] = MISSING

        pool = rng.permutation(elig_idx[~cluster[elig_idx]])
        sizes = [n_iso] + [int(rates[k] * n_e) for k in
                           ("duplicate", "bad_transform", "attr_mismatch", "out_of_order", "delayed_inside", "delayed_beyond")]
        cuts = np.cumsum([0] + sizes)
        miss, dupi, badt, attr, ooo, din, dbe = (np.sort(pool[cuts[i]:cuts[i + 1]]) for i in range(7))

        arrival[miss] = np.inf
        label[miss] = MISSING
        dup[dupi] = True
        label[dupi] = DUPLICATE
        label[badt] = BAD_TRANSFORM
        label[attr] = ATTR_MISMATCH
        label[ooo] = INCOMPLETE
        arrival[din] = event_ts[din] + rng.uniform(1.0, SLA_HOURS - 0.05, size=len(din))
        arrival[dbe] = event_ts[dbe] + SLA_HOURS + rng.uniform(0.5, 30.0, size=len(dbe))

        # repairs: some isolated missing rows are re-sent during the session sequence
        if sessions > 1:
            old = miss[hour[miss] < HISTORY_HOURS - 30]
            rep = rng.choice(old, size=int(rates["repair_fraction"] * len(old)), replace=False) if len(old) else old
            arrival[rep] = t0 + rng.integers(1, sessions, size=len(rep)) - 0.5

        drift = None
        if rates["partition_drift"] > 0:
            clean = eligible & (label == 0) & ~dup & np.isfinite(arrival)
            cidx = np.nonzero(clean)[0]
            pick = rng.choice(cidx, size=int(rates["partition_drift"] * n_e), replace=False)
            drift = np.zeros(n, np.int8)
            drift[pick] = rng.choice(np.array([-2, -1, 1, 2, 3], np.int8), size=len(pick))
            drift = (np.clip(hour.astype(np.int64) + drift, 0, n_hours - 1) - hour).astype(np.int8)

        # attribute overrides
        o_idx = np.concatenate([badt, attr, ooo])
        o_cents = cents[o_idx].copy()
        o_cur = currency[o_idx].copy()
        o_state = np.full(len(o_idx), COMPLETED, np.int16)
        nb = len(badt)
        kind = rng.integers(0, 3, size=nb)
        o_cents[:nb] = np.where(kind == 0, cents[badt] * 100, np.where(kind == 1, -cents[badt], cents[badt]))
        o_state[:nb] = np.where(kind == 2, rng.choice([FAILED, REFUNDED], size=nb), COMPLETED)
        na = len(attr)
        ak = rng.integers(0, 2, size=na)
        o_cur[nb:nb + na] = np.where(ak == 0, (currency[attr] + 1) % 3, currency[attr])
        o_cents[nb:nb + na] = np.where(ak == 1, cents[attr] + rng.integers(1, 500, size=na), cents[attr])
        o_state[nb + na:] = rng.choice(PRED_COMPLETED, size=len(ooo))
        order = np.argsort(o_idx)

        W.dests.append(DestTruth(name=tf["name"], tf=tf, arrival=arrival, label=label, dup=dup, cluster=cluster,
                                 o_idx=o_idx[order], o_cents=o_cents[order], o_cur=o_cur[order].astype(np.int8),
                                 o_state=o_state[order], cluster_pids=cluster_pids, drift=drift))
    return W
