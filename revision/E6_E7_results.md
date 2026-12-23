# E6/E7 reuse correctness

## Current result (cross-partition residue, snapshot token, probe bytes)

Superseded, in the historical sections below:

- “14 passed” is the suite before the cross-partition copy fixture. The current suite is 21 tests.
- “The remembered residue is the key-repaired residue” was false when a local attribute mismatch and another copy of the same transaction existed. The guard kept both classes. It now drops every class for a rematched key and appends the key join.
- “Byte totals were not charged” when `key_rematched` was 0. Empty probes are now charged. The small-perf line “4.78 MB unchanged” rounds the same at two decimals; the exact transfer rose by the probe (6,480 bytes on t1, 6,400 bytes on t5). Scan, strategy, and F1 on that run did not change.
- “Edits are only in `recon/systems.py`” describes the earlier pass. This pass also edits `recon/mv_baseline.py`.

### Pytest

Command:

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
PYTHONPATH="/Users/rohit/Desktop/reconciliation-experiments:/Users/rohit/discord-signal-trader/.venv/lib/python3.14/site-packages" \
  .venv311/bin/python -m pytest tests/test_reuse_correctness.py -q --tb=line -p no:cacheprovider
```

Before this pass, with the new tests already in the file and the old guard: **4 failed, 17 passed**. The failures were `test_e7d_attr_plus_cross_partition_copy` (got duplicate and attribute mismatch; the key join is only the duplicate), both materialized-view tests (`AttributeError` because `__init__` did not call `reset`), and `test_probe_bytes_counted_when_lookup_misses` (`KeyError: key_probes`). Move, duplicate-across-hours, and attribute-change-across-hours already matched the full key join.

After: **21 passed in 0.10s**. Every new cross-partition case, including a second turn that rereads the pre-guard partition cache, matches a fresh key join on `(dest, txn_id, class, pid, cents, service, merchant)`.

`tests/test_refinement.py --n 50000 --pairs 48 --workers 2` was rerun (`revision/refinement_guard_fix.json`). Same counts as the historical after file: safe 25, safe mismatches 0, unsafe 23, unsafe accepted 0, naive wrong 12, missed rows 991, extra rows 0.

### What changed

| Fix | Where |
|---|---|
| Drop every finding for a rematched `(destination, txn_id)`, then append the key-join residue | `recon/systems.py:109` inside `drift_guard` (`systems.py:60`) |
| Probe bytes: 8-byte request per key plus 8-byte empty marker per miss, always added to `bytes_transferred`; `probe_bytes` kept separate | `systems.py:56-57`, `systems.py:94-100`, charged from `Proposed.turn` at `systems.py:396-409` |
| `guard_s` times only `drift_guard` | `systems.py:392-394` |
| Hour bounds must be integers; `10.0` is refused | `systems.py:125-130` |
| Fixed window clamped at partition 0 | `systems.py:211`, `systems.py:274` |
| Materialized view calls `reset` from `__init__` and filters only when the snapshot token matches | `recon/mv_baseline.py:43-44`, `mv_baseline.py:62-66` |

`CDCRules` still refreshes only when `T` changes (`systems.py` `refreshed_T`). That hole is not the materialized-view baseline and was not changed.

Drift-guard wall time on E2 first turn, tag `guard_fix`, mean of seeds 7, 11, 19: **0.127 s of 0.177 s** at 1M (probe 0.128 MB, 7,986 probes, 0 rematches) and **2.444 s of 3.379 s** at 10M (probe 2.554 MB, 159,627 probes, 0 rematches). Full tables are in `revision/E2/E2.md`.

## Historical pass (superseded where the banner above says so)

Submitted snapshot: `/Users/rohit/Desktop/reconciliation-experiments_baseline_2026-12-14` (marker `revision/BASELINE_READY`).

Edits are only in `recon/systems.py`. `recon/engine.py` and `recon/scoring.py` are unchanged. The partition-local slice is still `engine.py:172-173` (`src.slice(p0, p1)` against `dst.slice(p0, p1)`).

## Commands

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
PYTHONPATH="/Users/rohit/Desktop/reconciliation-experiments:/Users/rohit/discord-signal-trader/.venv/lib/python3.14/site-packages" \
  .venv311/bin/python -m pytest tests/test_reuse_correctness.py -v --tb=short -p no:cacheprovider
PYTHONPATH=. .venv311/bin/python tests/test_refinement.py --n 50000 --pairs 48 --workers 2 --out revision/refinement_after.json
PYTHONPATH=. .venv311/bin/python run_perf.py --workload small --sessions 1 --workers 2 --only proposed,conv_locked --out revision/perf_small_after.jsonl
```

The experiment venv has no pytest. The run used pytest 9.1.1 already installed under the discord-signal-trader venv. No packages were installed.

## Pytest

Before (`revision/E6_E7_before.txt`):

```
4 failed, 10 passed in 0.41s
```

After (`revision/E6_E7_after.txt`):

```
14 passed in 0.26s
```

Record identity is `(dest_index, txn_id, class)`. Class 1 is `missing`, 4 is `attribute_mismatch`, 6 is `unresolved`. Txn ids are `1000000000 + fixture id`. Destination 0 is `settlement`.

## Fixes

1. **Partial-hour boundaries are rejected** (`hour_aligned`, `systems.py:99-109`; `Proposed.turn` `systems.py:316-318`). Strategy `unsupported`. The fast path is not allowed to drop a whole hour.
2. **Fast path requires the snapshot token, not only `T`** (`snapshot_token`, `systems.py:112-118`; check at `systems.py:321`). The token is the billing and destination version arrays on the cached spec’s partition range.
3. **Key repair before the residue is remembered** (`drift_guard` at `systems.py:371`). A destination row in another partition is recompared by `txn_id`. Probe bytes are added to the account only when `key_rematched > 0`.

`_PartitionCache.get` (`systems.py:192-195` in the submitted file) is unchanged: a hit still requires the source and destination version of that same pid. Unaffected pids stay reusable.

## Per test

### E6a narrow destination, hours, amount, and all three

Fixture `_e6_world`: hours 10–12, settlement and ledger, one clean settlement match (txn 5, hour 11), missings at 8000 and 1000 cents. Wide spec `h0=0,h1=30,bound=6`, then one narrowing.

| Case | Expected | Before | After |
|---|---|---|---|
| dests → settlement only | reuse, equals key oracle | PASS `narrow_prior_residue` | PASS |
| hours → `[10, 11)` | reuse, equals key oracle | PASS | PASS |
| amount ≥ 5000 cents | reuse, equals key oracle | PASS | PASS |
| all three | reuse; settlement missings txn 1 and txn 3 | PASS | PASS |

Reuse path: fast path. Root cause: none. `is_refinement` (`systems.py:93-96`) already accepts these three tightenings, and the residue really is a filter of the previous one when versions are unchanged.

### E6b partial-hour boundary

Fixture: txn 11 at event 10.2 and txn 12 at 10.8, same hour, both missing. Follow-up spec `h0=10.5, h1=11` after an aligned wide turn. Timestamp truth is `{txn 12 missing}`.

| | Expected | Actual |
|---|---|---|
| Before | unsupported, or exactly `{txn 12}` | FAIL. Strategy `narrow_prior_residue`, got `[]`. Hour `10 >= 10.5` dropped both rows. |
| After | same | PASS. Strategy `unsupported` on the follow-up and on a fresh `Proposed` given only the partial spec. |

Reuse path before: fast path. `is_refinement` treats `10.5 >= 0` as a narrower hour range (`systems.py:93-96` submitted). `apply_spec_filter` (`systems.py:36-42`) then keeps `hour >= 10.5`, which cannot see the 10.8 row inside hour 10.

Root cause: submitted `Proposed.turn` `systems.py:284-287`, which filtered on `T` and `is_refinement` with no alignment check.

### E6c changed spec

Same world. Each case starts from a cached spec that is not a refinement of the next one (bound 6→12, `h0` 12→0, add ledger, amount 5000→none).

| Case | Expected | Before | After |
|---|---|---|---|
| bound, broaden, add dest, relax amount | recompute, not `narrow_prior_residue`, equals key oracle | PASS all four | PASS |

`is_refinement` is already false, so the fast path never filtered these. Closed partitions stayed sound for a bound change: a larger bound only flips waiting/missing in the open window, and that window is recomputed (`systems.py:353-355`). No cache-key change was required, which is why the small-perf reuse counts did not move.

Inexpressible fields: PASS before and after. `Spec` is only `dests, h0, h1, bound, amount_min, group_by`.

### E6c counterexample (correlation key)

Fixture: txn 5 is a clean settlement match in hour 11. After the wide turn, `settlement.txn_id += 1` with **no** version bump. Narrow to `[11, 12)`.

| | Expected | Actual |
|---|---|---|
| Before and after | reuse, and the reused set is **not** the key oracle | PASS. Strategy `narrow_prior_residue`, got `[]`. Oracle is `{txn 5 missing, txn 6 unresolved}`. |

This is the contract hole, not a bugfix. See the proof.

### E7a new snapshot, same T

Fixture: missings txn 31 (hour 10) and txn 32 (hour 15). After the wide turn, insert a matching settlement row for txn 31 in hour 10 and bump that destination partition’s version. `T` stays 48. Follow-up narrows to `[10, 11)`.

| | Expected | Actual |
|---|---|---|
| Before | recompute; empty (the row now matches) | FAIL. Strategy `narrow_prior_residue` (submitted `systems.py:284`). |
| After | recompute; empty, equals key oracle | PASS. Strategy `record` (version token miss). |

Reuse path before: fast path on `last_T == ctx.T` only. The partition cache was never consulted.

### E7b cross-partition destination

Fixture: txn 41’s settlement row is in hour 20; its source row is in hour 10. Txn 42 matches inside hour 10. Then the hour-20 amount is changed by 50 cents and only that destination pid’s version is bumped. `last_T` is cleared so the second step cannot use the fast path.

| Step | Expected | Before | After |
|---|---|---|---|
| First compare | key oracle is empty (the row matches across partitions) | FAIL. Strategy `record`. Got `(txn 41, missing)` and `(txn 41, unresolved)`. | PASS. Empty. `key_rematched >= 1`. |
| Update off-partition amount | one `attribute_mismatch`; source pid not required to be the only invalidation | not reached (assertion failed on step 1) | PASS. `attribute_mismatch` on txn 41. `key_rematched >= 1`. |

Root cause: `engine.py:172-173` compares one pid range on both sides. Submitted `Proposed.turn` never called `drift_guard` (`systems.py:56-90`). The cache key is `(dest, pid, version[pid])`, so a version bump on hour 20 does not by itself rewrite hour 10’s cached missing. The repair runs on the assembled residue (`systems.py:371`) and the remembered `last_res` is the repaired one.

### E7c unrelated partition

Fixture: clean matches in hour 10 (txn 51) and hour 20 (txn 52). Delete txn 52 and bump only pid `20*8+0 = 160`. Same spec, same `T`.

| | Expected | Before | After |
|---|---|---|---|
| Result | `{txn 52 missing}` | FAIL. Strategy `narrow_prior_residue` (the deletion was invisible). | PASS. Equals key oracle. |
| Partitions | pid 160 invalidated; pid 80 reused; pid 80 not invalidated | fast path, no pid lists | PASS. `invalidated_pids` contains 160, `reused_pids` contains 80. |

Reuse path after: partition cache, not the fast path. The version token misses, then `_PartitionCache.get` hits every closed pid whose own version did not change.

## Regression

`tests/test_refinement.py --n 50000 --pairs 48 --workers 2` (seed 42, three sessions): identical JSON before and after.

```
safe_pairs 25, safe_mismatch 0, unsafe_pairs 23, unsafe_accepted 0
unsafe_naive_wrong 12 (dest 3/4, time 8/9, amount 1/2, bound 0/8)
unsafe_naive_missed_rows 991, unsafe_naive_extra_rows 0
```

`run_perf.py --workload small --sessions 1 --workers 2 --only proposed,conv_locked`:

| Turn | Strategy, F1, scan, bytes transferred | Change |
|---|---|---|
| proposed t1 | `record`, F1 1.0000, scan 184322, 4.78 MB | unchanged |
| proposed t2, t3, t4 | `narrow_prior_residue`, F1 1.0000, scan 0, 0 MB | unchanged |
| proposed t5 | `record+reuse`, F1 1.0000, scan 8314, 0.22 MB | unchanged |
| conv_locked t1–t5 | `locked_record`, F1 1.0000, same scans and bytes | unchanged |

Wall clock moved by a few milliseconds (proposed t1 0.034 s → 0.043 s). That is the key-index probe on true missings. `key_rematched` was 0, so byte totals were not charged. Previously reported F1, strategy, scan, and transfer numbers on this small co-partitioned run did not change.

Not re-run: the 10M cloud logs, the adversarial drift sweep. `Proposed.turn` now returns the key-repaired residue, so a future “guard off” score of `turn()` output will not show partition-local false missings. `run_adversarial.py` still calls `drift_guard` again; a second pass on an already repaired residue rematches nothing.

## Proof (III-F, III-G, VI-C)

**Claim.** Let `R(S)` be the key-repaired discrepancy set of a supported spec `S` on a snapshot. A later spec `N` may be answered by filtering `R(S)`, and that filter is equal to executing `N`, when all of the following hold:

1. `S.h0`, `S.h1`, `N.h0`, `N.h1` are whole hours. The partition id is `hour * 8 + shard`. A cut that is not on an hour boundary is not a predicate on that id.
2. `N.dests ⊆ S.dests`.
3. `S.h0 ≤ N.h0` and `N.h1 ≤ S.h1`.
4. `N.bound = S.bound`. The delay bound decides missing versus still-waiting. It is not a filter of an already classified missing.
5. The amount threshold only tightens: `N.amount_min` is null only if `S.amount_min` is null, otherwise `N.amount_min ≥ S.amount_min`. Rows below the old threshold were eligible in `R(S)` and can be dropped. Rows the old threshold excluded are not in `R(S)` and cannot be invented by a filter.
6. The snapshot token of `S` is unchanged: for every partition in `[S.h0, S.h1)`, the billing version and the version of every destination in `S.dests` are the same values that were current when `R(S)` was built. Equal logical time `T` is not that token.
7. Outside the spec, and therefore not checked by `is_refinement`: the source system stays billing, the entity grain stays one transaction, eligibility stays `COMPLETED`, and the correlation key stays `txn_id`.

Under (1)–(6), every finding of `N` is a finding of `S` whose destination, hour, and amount still qualify, and every such finding of `S` still qualifies for `N`. The fast path (`narrow_prior_residue`) is that filter. Anything else recomputes. A recomputed closed partition is taken from the partition cache only when that pid’s own source and destination versions still match the cached entry; other pids are not invalidated.

**Counterexample.** Txn 5 matches in settlement inside hour 11. Rewrite `settlement.txn_id` by +1 and do not bump the partition version. `N = settlement, hours [11, 12), bound 6` is a refinement of the wide spec, and the fast path returns the empty cached residue. A fresh key compare returns txn 5 missing and txn 6 an unresolved orphan. The spec has no field for the correlation key, so the refinement rule’s premise is false. The caller has to publish a new version or the reuse is unsound. The same hole is a partial-hour window `[10.5, 11)` over events at 10.2 and 10.8: filtering hours keeps neither row, while the timestamp-aware answer keeps only 10.8. That input is now `unsupported` rather than a silent empty residue.

## Diff (`recon/systems.py` against the baseline)

```diff
@@ -96,6 +96,27 @@
             and (old.amount_min is None or (new.amount_min is not None and new.amount_min >= old.amount_min)))
 
 
+def hour_aligned(spec):
+    """Hour bounds must be whole hours. A cut inside an hour is not a residue filter."""
+    def aligned(value):
+        if isinstance(value, bool):
+            return False
+        if isinstance(value, (int, np.integer)):
+            return True
+        if isinstance(value, (float, np.floating)):
+            return float(value).is_integer()
+        return False
+    return aligned(spec.h0) and aligned(spec.h1)
+
+
+def snapshot_token(dests, p0, p1):
+    """Bytes of the billing and destination partition versions on [p0, p1)."""
+    parts = [E.STORES["billing"].version[p0:p1].tobytes()]
+    for name in sorted(dests):
+        parts.append(name.encode() + b"\0" + E.STORES[name].version[p0:p1].tobytes())
+    return b"\0".join(parts)
+
@@ reset
+        self.last_token = None
+    def _snapshot_current(self): ... snapshot_token(last_spec) == last_token
+    def _remember_snapshot(self, spec): ... last_token = snapshot_token(spec)
@@ Proposed.turn
-        if self.last_T == ctx.T and is_refinement(spec, self.last_spec):
+        if not hour_aligned(spec):
+            return empty, zero account, strategy "unsupported"
+        if self.last_T == ctx.T and is_refinement(spec, self.last_spec) and self._snapshot_current():
             filter last_res
+            self._remember_snapshot(spec)
             return strategy "narrow_prior_residue"
         # cache loop also records reused_pids and invalidated_pids
         r = apply_spec_filter(...)
+        r, gacct = drift_guard(r, spec, ctx)
+        self._remember_snapshot(spec)
+        # add guard bytes only when gacct["rematched"] > 0
+        return strategy, reused_pids, invalidated_pids, key_rematched
```
