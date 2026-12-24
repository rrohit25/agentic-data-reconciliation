"""Place in tests/ beside test_reuse_correctness.py. Run with python -m pytest.
The reference joins all copies by transaction ID before applying the time window.
These tests assume that same semantics for both fresh and reused comparisons.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reuse_correctness import W, S, G, full_recs, key_oracle


def window(start, end):
    return S.Spec(dests=("settlement",), h0=start, h1=end, bound=W.BOUND)


def test_versioned_update_outside_original_range():
    W.install([W.bill(41, 8000, 10, 0.3)],
              {"settlement": [W.settlement(41, 8000, 20)]})
    ctx = W.ctx(("settlement",))
    engine = S.Proposed()
    initial = window(0, 15)
    old = engine.turn(initial, ctx)[0]
    assert full_recs(old) == full_recs(key_oracle(initial, ctx)) == []
    assert W.set_amount("settlement", 41, 8050) == W.pid(20, 0)
    follow = window(9, 12)
    result, _, info = engine.turn(follow, ctx)
    reference = key_oracle(follow, ctx)
    assert reference["cls"].tolist() == [G.ATTR_MISMATCH]
    assert full_recs(S.Proposed().turn(follow, ctx)[0]) == full_recs(reference)
    assert full_recs(result) == full_recs(reference), info["strategy"]


def test_cross_window_duplicate_on_unchanged_snapshot():
    W.install([W.bill(41, 8000, 10, 0.3)],
              {"settlement": [W.settlement(41, 8000, 10),
                              W.settlement(41, 8000, 20)]})
    ctx = W.ctx(("settlement",))
    engine = S.Proposed()
    initial, narrow = window(0, 30), window(0, 15)
    wide = engine.turn(initial, ctx)[0]
    assert full_recs(wide) == full_recs(key_oracle(initial, ctx))
    filtered = engine.turn(narrow, ctx)[0]
    fresh = S.Proposed().turn(narrow, ctx)[0]
    reference = key_oracle(narrow, ctx)
    assert reference["cls"].tolist() == [G.DUPLICATE]
    assert full_recs(filtered) == full_recs(reference)
    assert full_recs(fresh) == full_recs(reference)


def test_incremental_view_can_relax_amount_after_filtered_build():
    from recon.mv_baseline import IncrementalMaterializedView
    W.install([W.bill(41, 8000, 10, .3), W.bill(42, 150000, 10, .3)],
              {"settlement": [W.settlement(41, 9000, 10), W.settlement(42, 150000, 10)]})
    ctx = W.ctx(("settlement",))
    for engine in (IncrementalMaterializedView(), S.Proposed(), S.Proposed("always")):
        for amount, delay in [(100000, 12), (None, 6), (200000, 6), (8000, 6)]:
            spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=delay, amount_min=amount)
            assert full_recs(engine.turn(spec, ctx)[0]) == full_recs(key_oracle(spec, ctx))


def test_revisit_skipped_partition_checks_its_own_delay_context():
    from recon.mv_baseline import IncrementalMaterializedView
    W.install([W.bill(41, 8000, 40, .3), W.bill(42, 5000, 10, .3)],
              {"settlement": [W.settlement(42, 5000, 10)]})
    ctx = W.ctx(("settlement",))
    engine = IncrementalMaterializedView()
    for end, delay in [(48, 12), (20, 6), (48, 6), (20, 12), (48, 12)]:
        spec = S.Spec(dests=("settlement",), h0=0, h1=end, bound=delay)
        assert full_recs(engine.turn(spec, ctx)[0]) == full_recs(key_oracle(spec, ctx))


def test_low_level_digest_preserves_orphan_below_source_threshold():
    from recon import engine as E
    W.install([W.bill(41, 150000, 10, .3)],
              {"settlement": [W.settlement(41, 150000, 10), W.settlement(43, 8000, 10)]})
    ctx = W.ctx(("settlement",))
    p = W.pid(10, 0)
    for threshold in (None, 8000, 8001, 100000, 200000):
        opts = dict(T=ctx.T, bound=6, amount_min=threshold, pushdown=True, bucket_size=8)
        record, digest = (E.run_task((k, 0, "settlement", p, p+1, opts))["residue"]
                          for k in ("record", "digest"))
        assert record["txn_id"].tolist() == [W.settlement(43, 8000, 10)["txn_id"]]
        assert record["cls"].tolist() == [G.UNRESOLVED]
        assert full_recs(digest) == full_recs(record)
