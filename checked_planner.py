"""Checked local entry point. The timed comparison kernels assume valid inputs."""
import math
from numbers import Integral, Real
import numpy as np
from recon import systems as S, engine as E, gen as G


def reason(spec, ctx):
    if not isinstance(spec, S.Spec) or not S.hour_aligned(spec):
        return "non-hour-aligned boundary"
    if not 0 <= spec.h0 < spec.h1 <= ctx.T:
        return "invalid window"
    if (not isinstance(spec.dests, tuple) or not spec.dests
            or any(not isinstance(d, str) or d not in ctx.dest_index or d not in E.STORES
                   for d in spec.dests) or len(set(spec.dests)) != len(spec.dests)):
        return "invalid destinations"
    if spec.group_by not in (None, "service", "merchant"):
        return "invalid grouping"
    a = spec.amount_min
    if a is not None and (isinstance(a, bool) or not isinstance(a, Integral)
                          or not 0 <= a <= 2**63-1):
        return "invalid cents"
    b = spec.bound
    if (isinstance(b, bool) or not isinstance(b, Real)
            or not 0 <= b <= 1.7976931348623157e308 or not math.isfinite(b)):
        return "invalid delay"
    if spec.h1 > min(len(E.STORES[d].version) for d in ("billing",)+spec.dests) // G.SHARDS:
        return "outside installed snapshot"
    return None


class CheckedPlanner:
    """One immutable installed snapshot. Recreate on installation; bump rules on mapping changes."""
    def __init__(self):
        self._engine = S.Proposed()
        self._identity = None
        self._source = None

    def reset(self):
        self._engine.reset()
        self._identity = None
        self._source = None

    def _reject(self, why):
        self.reset()
        return None, S._zero_acct(), dict(strategy="unsupported", reason=why)

    def turn(self, spec, ctx, *, rules):
        if not isinstance(rules, str) or not rules.strip():
            return self._reject("missing rules identifier")
        why = reason(spec, ctx)
        if why:
            return self._reject(why)
        source = E.STORES["billing"]
        identity = rules, tuple(ctx.dest_index.items()), ctx.T, source.version.tobytes()
        if self._source is not source or self._identity != identity:
            self.reset()
            keys = source.cols["txn_id"]
            if np.unique(keys).size != len(keys):
                return self._reject("duplicate source key")
            self._source, self._identity = source, identity
        return self._engine.turn(spec, ctx)
