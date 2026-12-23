"""Scoring against planted ground truth (paper Section 4.4, 4.6)."""
import numpy as np
from . import gen as G

KEY_SHIFT = 34


def _keys(dest, txn):
    return (dest.astype(np.int64) << KEY_SHIFT) | (txn.astype(np.int64) - G.TXN_BASE)


def truth_for_spec(W, spec, T, dest_index, bound=None):
    bound = spec.bound if bound is None else bound
    m = (W.src["hour"] >= spec.h0) & (W.src["hour"] < spec.h1) & (W.src["hour"] < T) & W.eligible
    if spec.amount_min is not None:
        m &= W.src_cents >= spec.amount_min
    idx = np.nonzero(m)[0]
    keys, cls, waiting = [], [], 0
    by_name = {d.name: d for d in W.dests}
    for dn in spec.dests:
        lab = W.truth_labels(by_name[dn], T, bound)[idx]
        waiting += int(np.count_nonzero(lab == G.WAITING))
        k = lab > 0
        keys.append(_keys(np.full(int(k.sum()), dest_index[dn]), W.src["txn_id"][idx[k]]))
        cls.append(lab[k])
    keys = np.concatenate(keys) if keys else np.zeros(0, np.int64)
    cls = np.concatenate(cls) if cls else np.zeros(0, np.int8)
    return keys, cls, waiting


def score(res, truth):
    t_keys, t_cls, t_wait = truth
    f_keys = _keys(res["dest"], res["txn_id"])
    f_cls = res["cls"]
    out = {}
    det_tp = len(np.intersect1d(f_keys, t_keys))
    out["n_findings"] = int(len(f_keys))
    out["n_truth"] = int(len(t_keys))
    out["det_precision"] = det_tp / len(f_keys) if len(f_keys) else 1.0
    out["det_recall"] = det_tp / len(t_keys) if len(t_keys) else 1.0
    fk = f_keys * 8 + f_cls
    tk = t_keys * 8 + t_cls
    tp_all = len(np.intersect1d(fk, tk))
    out["cls_precision"] = tp_all / len(fk) if len(fk) else 1.0
    out["cls_recall"] = tp_all / len(tk) if len(tk) else 1.0
    pr, rc = out["cls_precision"], out["cls_recall"]
    out["cls_f1"] = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
    for c, name in G.CLASS_NAMES.items():
        fc, tc = fk[f_cls == c], tk[t_cls == c]
        tp = len(np.intersect1d(fc, tc))
        p = tp / len(fc) if len(fc) else (1.0 if not len(tc) else 0.0)
        r = tp / len(tc) if len(tc) else 1.0
        out[f"{name}_n_true"] = int(len(tc))
        out[f"{name}_n_found"] = int(len(fc))
        out[f"{name}_precision"] = p
        out[f"{name}_recall"] = r
        out[f"{name}_f1"] = 2 * p * r / (p + r) if p + r else 0.0
    fm = f_keys[f_cls == G.MISSING]
    out["false_missing"] = int(len(np.setdiff1d(fm, t_keys[t_cls == G.MISSING])))
    out["truth_waiting"] = t_wait
    return out


def shared_window_groups(res, elig_per_pid, min_rows=5, min_frac=0.5):
    """Group missing findings that share one (destination, ingestion partition). Hypothesis, not cause."""
    m = res["cls"] == G.MISSING
    key = res["dest"][m].astype(np.int64) * 10_000_000 + res["pid"][m]
    u, c = np.unique(key, return_counts=True)
    pid = u % 10_000_000
    frac = c / np.maximum(1, elig_per_pid[pid])
    sel = (c >= min_rows) & (frac >= min_frac)
    return u[sel], c[sel]


def score_groups(group_keys, res, W, spec, T, dest_index):
    planted = []
    for dn in spec.dests:
        d = next(x for x in W.dests if x.name == dn)
        cp = d.cluster_pids[(d.cluster_pids // G.SHARDS >= spec.h0) & (d.cluster_pids // G.SHARDS < spec.h1)
                            & ((d.cluster_pids // G.SHARDS + 1 + spec.bound) <= T)]
        planted.append(dest_index[dn] * 10_000_000 + cp)
    planted = np.concatenate(planted) if planted else np.zeros(0, np.int64)
    tp = len(np.intersect1d(group_keys, planted))
    # rows assigned to a reported group that are not members of a planted failed partition
    m = res["cls"] == G.MISSING
    k = res["dest"][m].astype(np.int64) * 10_000_000 + res["pid"][m]
    in_group = np.isin(k, group_keys)
    txn = res["txn_id"][m][in_group] - G.TXN_BASE
    dests = res["dest"][m][in_group]
    names = W.dest_names()
    wrong = 0
    for di in np.unique(dests):
        cl = next(x for x in W.dests if x.name == names[di]).cluster
        wrong += int(np.count_nonzero(~cl[txn[dests == di]]))
    return dict(groups_reported=int(len(group_keys)), groups_planted=int(len(planted)),
                group_precision=tp / len(group_keys) if len(group_keys) else 1.0,
                group_recall=tp / len(planted) if len(planted) else 1.0,
                rows_wrongly_grouped=wrong)
