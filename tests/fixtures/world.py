"""Small deterministic worlds for the E6/E7 reuse tests.

Rows are co-partitioned unless a destination hour is set differently from the
source hour. Snapshot time and the delay bound are fixed so every planted hour
is inside the closed-partition region.
"""
import numpy as np

from recon import engine as E
from recon import gen as G
from recon import systems as S

T = 48.0
BOUND = 6.0
N_PID = 56 * G.SHARDS
TXN = 1_000_000_000


class InlinePool:
    """In-process map so tests see the stores installed in this process."""

    def map(self, fn, tasks, chunksize=1):
        return [fn(t) for t in tasks]


class _Names:
    def __init__(self, names):
        self._names = list(names)

    def dest_names(self):
        return list(self._names)


def ctx(dest_names, T=T, workers=2):
    return S.Ctx(InlinePool(), workers, T, _Names(dest_names))


def _pack(rows, float_amount):
    keys = ("txn_id", "amount", "currency", "state", "merchant", "service", "shard", "hour", "event_ts")
    if not rows:
        return {k: np.zeros(0, _dtype(k, float_amount)) for k in keys}
    cols = {k: [] for k in keys}
    for row in rows:
        for k in keys:
            cols[k].append(row[k])
    return {k: np.asarray(v, _dtype(k, float_amount)) for k, v in cols.items()}


def _dtype(key, float_amount):
    if key == "txn_id":
        return np.int64
    if key == "amount":
        return np.float64 if float_amount else np.int64
    if key in ("currency", "state"):
        return np.int16
    if key == "merchant":
        return np.int32
    if key == "service":
        return np.int16
    if key == "shard":
        return np.int16
    if key == "hour":
        return np.int32
    if key == "event_ts":
        return np.float64
    raise KeyError(key)


def bill(txn, cents, hour, frac, shard=0, state=G.COMPLETED, merchant=7, service=3, currency=0):
    return dict(txn_id=TXN + txn, amount=cents / 100.0, currency=currency, state=state,
                merchant=merchant, service=service, shard=shard, hour=hour, event_ts=hour + frac)


def settlement(txn, cents, hour, shard=0, merchant=7, service=3, currency=0, state=None):
    if state is None:
        state = G.COMPLETED + 10
    return dict(txn_id=TXN + txn, amount=int(cents), currency=currency, state=state,
                merchant=merchant, service=service, shard=shard, hour=hour, event_ts=0.0)


def install(billing, dests, n_pid=N_PID):
    """Replace the process-global stores. `dests` maps a catalog name to row dicts."""
    E.TF.clear()
    E.TF.update({
        "settlement": dict(name="settlement", unit="cents", sign=1, state_base=10),
        "ledger": dict(name="ledger", unit="dollars", sign=-1, state_base=20),
    })
    snap = {"billing": _pack(billing, float_amount=True)}
    for name, rows in dests.items():
        snap[name] = _pack(rows, float_amount=False)
    E.install(snap, n_pid)
    return n_pid


def pid(hour, shard=0):
    return int(hour) * G.SHARDS + int(shard)


def advance(name, pids, n_pid=N_PID):
    """Reinstall the current store contents and bump `name`'s versions at `pids`."""
    prev = {n: E.STORES[n] for n in E.STORES}
    snap = {n: {k: np.array(v, copy=True) for k, v in st.cols.items()} for n, st in prev.items()}
    changed = {n: np.zeros(0, np.int64) for n in snap}
    changed[name] = np.asarray(list(pids), np.int64)
    E.install(snap, n_pid, prev=prev, changed=changed)


def drop_txn(name, txn, n_pid=N_PID):
    st = E.STORES[name]
    hit = np.nonzero(st.cols["txn_id"] == TXN + txn)[0]
    hour = int(st.cols["hour"][hit[0]])
    shard = int(st.cols["shard"][hit[0]])
    keep = np.ones(len(st.cols["txn_id"]), bool)
    keep[hit] = False
    prev = {n: E.STORES[n] for n in E.STORES}
    snap = {n: {k: np.array(v, copy=True) for k, v in st0.cols.items()} for n, st0 in prev.items()}
    snap[name] = {k: v[keep] for k, v in snap[name].items()}
    changed = {n: np.zeros(0, np.int64) for n in snap}
    changed[name] = np.asarray([pid(hour, shard)], np.int64)
    E.install(snap, n_pid, prev=prev, changed=changed)
    return pid(hour, shard)


def add_row(name, row, n_pid=N_PID):
    prev = {n: E.STORES[n] for n in E.STORES}
    snap = {n: {k: np.array(v, copy=True) for k, v in st.cols.items()} for n, st in prev.items()}
    extra = _pack([row], float_amount=False)
    snap[name] = {k: np.concatenate([snap[name][k], extra[k]]) for k in snap[name]}
    changed = {n: np.zeros(0, np.int64) for n in snap}
    changed[name] = np.asarray([pid(row["hour"], row["shard"])], np.int64)
    E.install(snap, n_pid, prev=prev, changed=changed)


def set_amount(name, txn, cents, n_pid=N_PID):
    st = E.STORES[name]
    hit = np.nonzero(st.cols["txn_id"] == TXN + txn)[0][0]
    hour = int(st.cols["hour"][hit])
    shard = int(st.cols["shard"][hit])
    prev = {n: E.STORES[n] for n in E.STORES}
    snap = {n: {k: np.array(v, copy=True) for k, v in st0.cols.items()} for n, st0 in prev.items()}
    snap[name]["amount"][hit] = int(cents)
    changed = {n: np.zeros(0, np.int64) for n in snap}
    changed[name] = np.asarray([pid(hour, shard)], np.int64)
    E.install(snap, n_pid, prev=prev, changed=changed)
    return pid(hour, shard)
