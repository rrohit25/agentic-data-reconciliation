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
