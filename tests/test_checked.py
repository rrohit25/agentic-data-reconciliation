from dataclasses import replace
import pytest
from test_reuse_correctness import W, S
from checked_planner import CheckedPlanner

SPEC = S.Spec(("settlement",), 0, 30)

def setup_case(duplicate=False):
    W.install([W.bill(41, 8000, 10, .3)] * (2 if duplicate else 1),
              {"settlement": [W.settlement(41, 8000, 10)]})
    return CheckedPlanner(), W.ctx(SPEC.dests)

@pytest.mark.parametrize("change", [
    dict(h0=.5), dict(h0=True), dict(h0=-1), dict(h1=49), dict(h0=30),
    dict(bound=-1), dict(bound=float("nan")), dict(bound=float("inf")),
    dict(amount_min=-1), dict(amount_min=1.1), dict(amount_min=True),
    dict(dests=()), dict(dests=("unknown",)), dict(dests=SPEC.dests*2),
    dict(group_by="invalid")])
def test_invalid_result_is_absent_and_resets_prior(change):
    planner, ctx = setup_case()
    clean, _, _ = planner.turn(SPEC, ctx, rules="a")
    assert len(clean["cls"]) == 0
    value, acct, info = planner.turn(replace(SPEC, **change), ctx, rules="a")
    assert value is None and info["strategy"] == "unsupported" and acct["rows_scanned"] == 0
    _, acct, info = planner.turn(SPEC, ctx, rules="a")
    assert info["strategy"] != "narrow_prior_residue" and acct["rows_scanned"] > 0

def test_rules_change_invalidates_both_caches():
    p, ctx = setup_case()
    p.turn(SPEC, ctx, rules="a")
    assert p.turn(SPEC, ctx, rules="a")[2]["strategy"] == "narrow_prior_residue"
    assert p.turn(SPEC, ctx, rules="b")[1]["rows_scanned"] > 0
    assert p.turn(SPEC, ctx, rules="")[0] is None

def test_duplicate_source_rejected():
    p, ctx = setup_case(duplicate=True)
    result, _, info = p.turn(SPEC, ctx, rules="a")
    assert result is None and info["reason"] == "duplicate source key"
