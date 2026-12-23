"""E6/E7 reuse correctness against a fresh key-based reference.

Decision vocabulary:
  reuse         fast path narrow_prior_residue
  recompute     any execution that reads partitions again
  unsupported   planner rejection (partial-hour boundary)

A returned residue is accepted only when it equals the reference. Unsupported
is accepted only where a partial-hour boundary cannot be filtered by hour.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import world as W
from recon import engine as E
from recon import gen as G
from recon import systems as S

WIDE = S.Spec(dests=("settlement", "ledger"), h0=0, h1=30, bound=W.BOUND, amount_min=None)


def recs(res):
    return set(zip(res["dest"].tolist(), res["txn_id"].tolist(), res["cls"].tolist()))


def full_recs(res):
    """Full residue record. The class triple alone misses a field-only corruption."""
    names = ("dest", "txn_id", "cls", "pid", "cents", "service", "merchant")
    n = len(res["txn_id"])
    return sorted(tuple(int(res[name][i]) for name in names) for i in range(n))


def assert_full(got, want, info):
    g, w = full_recs(got), full_recs(want)
    assert g == w, (
        f"strategy={info.get('strategy')} decision={decision(info.get('strategy', ''))}\n"
        f" got={g}\n want={w}"
    )


def decision(strategy):
    if strategy == "narrow_prior_residue":
        return "reuse"
    if str(strategy).startswith("unsupported"):
        return "unsupported"
    return "recompute"


def key_oracle(spec, ctx):
    """Match on txn_id across partitions, then apply the spec as a filter."""
    n = E.STORES["billing"].version.shape[0]
    source = E.STORES["billing"].slice(0, n, E.SRC_COLS)
    parts = []
    for name in spec.dests:
        dest = E.STORES[name].slice(0, n, E.DST_COLS)
        residue, _ = E.compare_rows(source, dest, E.TF[name], ctx.dest_index[name], ctx.T, spec.bound, spec.amount_min)
        parts.append(residue)
    return S.apply_spec_filter(E.concat_residues(parts), spec, ctx.dest_index)


def assert_equal(got, want, info):
    g, w = recs(got), recs(want)
    assert g == w, f"strategy={info.get('strategy')} decision={decision(info.get('strategy', ''))}\n got={sorted(g)}\n want={sorted(w)}"


def _e6_world():
    billing = [
        W.bill(1, 8000, 10, 0.2),
        W.bill(2, 8000, 12, 0.2),
        W.bill(3, 8000, 10, 0.4),
        W.bill(4, 1000, 10, 0.6),
        W.bill(5, 8000, 11, 0.3),
    ]
    # txn 5 is a clean co-partitioned settlement match and must not be reported.
    dests = {
        "settlement": [W.settlement(5, 8000, 11)],
        "ledger": [],
    }
    W.install(billing, dests)
    return W.ctx(("settlement", "ledger"))


def _run_wide(prop, ctx):
    got, _, info = prop.turn(WIDE, ctx)
    assert_equal(got, key_oracle(WIDE, ctx), info)
    assert decision(info["strategy"]) == "recompute"
    return got


def test_e6a_narrow_dest():
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "reuse"
    assert info["strategy"] == "narrow_prior_residue"
    assert_equal(got, key_oracle(spec, ctx), info)


def test_e6a_narrow_hours():
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    spec = S.Spec(dests=("settlement", "ledger"), h0=10, h1=11, bound=W.BOUND)
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "reuse"
    assert_equal(got, key_oracle(spec, ctx), info)


def test_e6a_narrow_amount():
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    spec = S.Spec(dests=("settlement", "ledger"), h0=0, h1=30, bound=W.BOUND, amount_min=5_000)
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "reuse"
    assert_equal(got, key_oracle(spec, ctx), info)
    assert all(cents >= 5_000 or cls == G.UNRESOLVED for cents, cls in zip(got["cents"].tolist(), got["cls"].tolist()))


def test_e6a_narrow_all():
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    spec = S.Spec(dests=("settlement",), h0=10, h1=11, bound=W.BOUND, amount_min=5_000)
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "reuse"
    assert_equal(got, key_oracle(spec, ctx), info)
    # txn 1 and txn 3 are both hour-10 settlement missings at or above the threshold.
    assert recs(got) == {
        (ctx.dest_index["settlement"], W.TXN + 1, G.MISSING),
        (ctx.dest_index["settlement"], W.TXN + 3, G.MISSING),
    }


def test_e6b_partial_hour_boundary():
    """Two missings share hour 10; the requested cut is 10.5. Only txn 12 qualifies."""
    billing = [W.bill(11, 8000, 10, 0.2), W.bill(12, 8000, 10, 0.8)]
    W.install(billing, {"settlement": []})
    ctx = W.ctx(("settlement",))
    wide = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    partial = S.Spec(dests=("settlement",), h0=10.5, h1=11, bound=W.BOUND)
    timestamp_truth = {(ctx.dest_index["settlement"], W.TXN + 12, G.MISSING)}

    prop = S.Proposed()
    prop.turn(wide, ctx)
    got, _, info = prop.turn(partial, ctx)
    _assert_partial(got, info, timestamp_truth)

    fresh, _, info2 = S.Proposed().turn(partial, ctx)
    _assert_partial(fresh, info2, timestamp_truth)


def _assert_partial(got, info, timestamp_truth):
    dec = decision(info["strategy"])
    if dec == "unsupported":
        assert info["strategy"] == "unsupported"
        return
    assert dec in ("reuse", "recompute")
    assert recs(got) == timestamp_truth, (
        f"partial-hour result is silently wrong strategy={info['strategy']} got={sorted(recs(got))} want={sorted(timestamp_truth)}"
    )


@pytest.mark.parametrize("kind", ["bound", "broaden", "dest", "amount"])
def test_e6c_changed_spec_bypasses_filter(kind):
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    if kind == "bound":
        spec = S.Spec(dests=WIDE.dests, h0=0, h1=30, bound=12.0)
    elif kind == "broaden":
        # First result was the wide window; broaden relative to a cached narrow base.
        prop = S.Proposed()
        base = S.Spec(dests=("settlement", "ledger"), h0=12, h1=30, bound=W.BOUND)
        prop.turn(base, ctx)
        spec = S.Spec(dests=("settlement", "ledger"), h0=0, h1=30, bound=W.BOUND)
    elif kind == "dest":
        prop = S.Proposed()
        base = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
        prop.turn(base, ctx)
        spec = WIDE
    else:
        prop = S.Proposed()
        base = S.Spec(dests=("settlement", "ledger"), h0=0, h1=30, bound=W.BOUND, amount_min=5_000)
        prop.turn(base, ctx)
        spec = WIDE
    assert S.is_refinement(spec, prop.last_spec) is False
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "recompute", info["strategy"]
    assert info["strategy"] != "narrow_prior_residue"
    assert_equal(got, key_oracle(spec, ctx), info)


def test_e6c_inexpressible_fields():
    fields = set(S.Spec.__dataclass_fields__)
    for hidden in ("source", "entity", "eligibility", "correlation", "correlation_key"):
        assert hidden not in fields
    assert fields == {"dests", "h0", "h1", "bound", "amount_min", "group_by"}


def test_e6c_counterexample_correlation_key():
    """A correlation-key change is invisible to Spec. Without a version bump the fast path reuses."""
    ctx = _e6_world()
    prop = S.Proposed()
    _run_wide(prop, ctx)
    # txn 5 is a clean settlement match in hour 11. Shifting its key makes it missing,
    # but the cached residue has no row to filter back in.
    E.STORES["settlement"].cols["txn_id"] += 1
    spec = S.Spec(dests=("settlement",), h0=11, h1=12, bound=W.BOUND)
    assert S.is_refinement(spec, prop.last_spec)
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "reuse"
    assert recs(got) == set()
    assert recs(key_oracle(spec, ctx)) == {
        (ctx.dest_index["settlement"], W.TXN + 5, G.MISSING),
        (ctx.dest_index["settlement"], W.TXN + 6, G.UNRESOLVED),
    }


def test_e7a_same_T_new_snapshot():
    billing = [W.bill(31, 8000, 10, 0.3), W.bill(32, 8000, 15, 0.3)]
    W.install(billing, {"settlement": []})
    ctx = W.ctx(("settlement",))
    prop = S.Proposed()
    wide = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    first, _, info = prop.turn(wide, ctx)
    assert (ctx.dest_index["settlement"], W.TXN + 31, G.MISSING) in recs(first)
    assert decision(info["strategy"]) == "recompute"

    W.add_row("settlement", W.settlement(31, 8000, 10))
    narrow = S.Spec(dests=("settlement",), h0=10, h1=11, bound=W.BOUND)
    assert S.is_refinement(narrow, prop.last_spec)
    assert prop.last_T == ctx.T
    got, _, info = prop.turn(narrow, ctx)
    assert info["strategy"] != "narrow_prior_residue"
    assert decision(info["strategy"]) == "recompute"
    assert_equal(got, key_oracle(narrow, ctx), info)
    assert recs(got) == set()


def _cross(billing, settlement):
    W.install(billing, {"settlement": settlement})
    ctx = W.ctx(("settlement",))
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    prop = S.Proposed()
    got, _, info = prop.turn(spec, ctx)
    assert_full(got, key_oracle(spec, ctx), info)
    # The partition cache stores the pre-guard slice. A later recompute must
    # still equal the key join after the guard runs again.
    prop.last_T = None
    again, _, info2 = prop.turn(spec, ctx)
    assert decision(info2["strategy"]) == "recompute"
    assert_full(again, key_oracle(spec, ctx), info2)
    return got, info


def test_e7d_attr_plus_cross_partition_copy():
    """Local attribute mismatch plus another copy in a different hour is one duplicate."""
    got, info = _cross(
        [W.bill(7, 8000, 10, 0.3)],
        [W.settlement(7, 8050, 10), W.settlement(7, 8000, 20)],
    )
    assert recs(got) == {(0, W.TXN + 7, G.DUPLICATE)}
    assert info.get("key_rematched", 0) >= 1


def test_e7d_move_across_hours():
    """The only destination copy sits in another hour and matches. The key join is empty."""
    got, _info = _cross(
        [W.bill(8, 8000, 10, 0.3)],
        [W.settlement(8, 8000, 20)],
    )
    assert recs(got) == set()


def test_e7d_duplicate_across_hours():
    """A co-partitioned match plus a second copy in another hour is only a duplicate."""
    got, _info = _cross(
        [W.bill(9, 8000, 10, 0.3)],
        [W.settlement(9, 8000, 10), W.settlement(9, 8000, 20)],
    )
    assert recs(got) == {(0, W.TXN + 9, G.DUPLICATE)}


def test_e7d_attribute_change_across_hours():
    """The only copy is in another hour and its amount differs. The key join is an attribute mismatch."""
    got, info = _cross(
        [W.bill(10, 8000, 10, 0.3)],
        [W.settlement(10, 8050, 20)],
    )
    assert recs(got) == {(0, W.TXN + 10, G.ATTR_MISMATCH)}
    assert info.get("key_rematched", 0) >= 1
    assert full_recs(got)[0][3] == W.pid(10, 0)


def test_e7a_mv_same_T_insert():
    """The materialized view must not treat T as the snapshot. A same-time insert invalidates it."""
    from recon.mv_baseline import MaterializedViewFullRefresh, compare_residues
    billing = [W.bill(31, 8000, 10, 0.3), W.bill(32, 8000, 15, 0.3)]
    W.install(billing, {"settlement": []})
    ctx = W.ctx(("settlement",))
    mv = MaterializedViewFullRefresh()
    wide = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    first, _, info = mv.turn(wide, ctx)
    assert (ctx.dest_index["settlement"], W.TXN + 31, G.MISSING) in recs(first)
    assert info["strategy"] == "initial_materialization"

    W.add_row("settlement", W.settlement(31, 8000, 10))
    narrow = S.Spec(dests=("settlement",), h0=10, h1=11, bound=W.BOUND)
    assert S.is_refinement(narrow, mv.spec)
    assert mv.T == ctx.T
    got, _, info = mv.turn(narrow, ctx)
    assert info["strategy"] != "filter_materialized_result"
    fresh, _, _ = S.ConvLocked().turn(narrow, ctx)
    assert compare_residues(got, fresh)["agree_fresh"]
    assert recs(got) == set()


def test_mv_filters_when_snapshot_version_is_unchanged():
    from recon.mv_baseline import MaterializedViewFullRefresh, compare_residues
    ctx = _e6_world()
    mv = MaterializedViewFullRefresh()
    mv.turn(WIDE, ctx)
    spec = S.Spec(dests=("settlement",), h0=10, h1=11, bound=W.BOUND)
    got, acct, info = mv.turn(spec, ctx)
    assert info["strategy"] == "filter_materialized_result"
    assert acct["rows_scanned"] == 0
    fresh, _, _ = S.ConvLocked().turn(spec, ctx)
    assert compare_residues(got, fresh)["agree_fresh"]


def test_probe_bytes_counted_when_lookup_misses():
    """A key probe that finds nothing still moves a request and an empty response."""
    billing = [W.bill(1, 8000, 10, 0.2), W.bill(2, 8000, 12, 0.2)]
    W.install(billing, {"settlement": []})
    ctx = W.ctx(("settlement",))
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    _got, acct, info = S.Proposed().turn(spec, ctx)
    assert info["key_rematched"] == 0
    assert info["key_probes"] == 2
    assert info["probe_bytes"] == 16 * 2
    assert acct["probe_bytes"] == 16 * 2
    assert acct["bytes_transferred"] >= info["probe_bytes"]


def test_e7b_cross_partition_destination():
    billing = [W.bill(41, 8000, 10, 0.3), W.bill(42, 8000, 10, 0.4)]
    # txn 41's destination row lives in hour 20. txn 42 is a co-partitioned match.
    W.install(billing, {"settlement": [W.settlement(41, 8000, 20), W.settlement(42, 8000, 10)]})
    ctx = W.ctx(("settlement",))
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    prop = S.Proposed()
    got, _, info = prop.turn(spec, ctx)
    assert_equal(got, key_oracle(spec, ctx), info)
    assert recs(got) == set()
    assert info.get("key_rematched", 0) >= 1

    # Update the off-partition row. Source partition version stays put.
    # Bypass the fast path so this step exercises the partition cache.
    moved = W.set_amount("settlement", 41, 8000 + 50)
    assert moved == W.pid(20, 0)
    prop.last_T = None
    got, _, info = prop.turn(spec, ctx)
    assert decision(info["strategy"]) == "recompute"
    assert info["strategy"] != "narrow_prior_residue"
    assert_equal(got, key_oracle(spec, ctx), info)
    assert recs(got) == {(ctx.dest_index["settlement"], W.TXN + 41, G.ATTR_MISMATCH)}
    assert W.pid(10, 0) in info.get("invalidated_pids", []) or info.get("key_rematched", 0) >= 1


def test_e7c_unrelated_partition_control():
    billing = [W.bill(51, 8000, 10, 0.3), W.bill(52, 8000, 20, 0.3)]
    W.install(billing, {"settlement": [W.settlement(51, 8000, 10), W.settlement(52, 8000, 20)]})
    ctx = W.ctx(("settlement",))
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    prop = S.Proposed()
    first, _, info = prop.turn(spec, ctx)
    assert recs(first) == set()
    assert decision(info["strategy"]) == "recompute"

    invalidated = W.drop_txn("settlement", 52)
    assert invalidated == W.pid(20, 0)
    got, _, info = prop.turn(spec, ctx)
    assert info["strategy"] != "narrow_prior_residue"
    assert decision(info["strategy"]) == "recompute"
    assert_equal(got, key_oracle(spec, ctx), info)
    assert recs(got) == {(ctx.dest_index["settlement"], W.TXN + 52, G.MISSING)}
    assert W.pid(20, 0) in info.get("invalidated_pids", [])
    assert W.pid(10, 0) in info.get("reused_pids", [])
    assert W.pid(10, 0) not in info.get("invalidated_pids", [])
