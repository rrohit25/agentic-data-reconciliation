# Proposed method versus a materialized view with full refresh

This comparison uses only the corrected E2 run, tag `guard_fix`, fingerprint `a7808c3650920cf5`, seeds 7, 11, and 19. Means are over those three seeds. The baseline is a **materialized view with full refresh**: it stores the record-level residue, filters that residue on an eligible follow-up, and otherwise recomputes every partition of the current specification. It is not an incremental view, and nothing below is a claim about incremental view maintenance in general.

`bytes` includes key-probe bytes. `probe` is that portion alone. `guard` is wall time inside `drift_guard` only. Agreement with a fresh record-level execution is 3/3 on every arm and turn, and planted-label class F1 is 1.0000. On this workload keys are co-partitioned, and `key_rematched` is 0, so the guard does not change the residue. It still takes the wall time below.

## Where they tie

Ordinary filtering turns: amount threshold (`t2`), destination narrowing (`t3`), and hour narrowing (`t6`).

At both 1M and 10M, on 9/9 seed-turn cells, both arms scan 0 rows and move 0 bytes. Both agree with fresh execution. Wall time is the in-memory filter: 0.000 s to 0.002 s. There is no scan winner on these turns.

The always-rerun ablation does not tie. At 10M the three filter turns together scan 97,931,203 rows and move 1,468.087 MB.

## Where refresh costs differ

10M rows, 4 destinations. This is the scale the benchmark has to carry.

| turn | what changed | view rows | proposed rows | view MB | proposed MB | view wall | proposed wall | of which guard |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| t1 initial | first materialization | 73,650,675 | 76,313,864 | 1,909.508 | 244.320 | 1.018 s | 3.379 s | 2.444 s |
| t4 delay bound | bound 6 h to 12 h, not a filter | 18,416,246 | 818,322 | 276.119 | 21.242 | 0.149 s | 0.019 s | 0.001 s |
| t5 destination update | repairs plus the new hour | 18,418,273 | 15,341,426 | 276.167 | 57.674 | 0.156 s | 1.175 s | 0.988 s |
| t7 tighter bound | bound 12 h to 6 h on the 72 h window | 5,864,282 | 438,342 | 87.820 | 6.877 | 0.035 s | 0.009 s | 0.000 s |

The same pattern at 1M rows, 2 destinations:

| turn | view rows | proposed rows | view MB | proposed MB | view wall | proposed wall | of which guard |
|---|---:|---:|---:|---:|---:|---:|---:|
| t1 | 3,682,346 | 3,814,681 | 95.462 | 12.227 | 0.033 s | 0.177 s | 0.127 s |
| t4 | 1,841,240 | 81,717 | 27.603 | 2.121 | 0.013 s | 0.003 s | 0.000 s |
| t5 | 1,841,375 | 594,075 | 27.607 | 3.310 | 0.013 s | 0.105 s | 0.084 s |
| t7 | 587,397 | 31,265 | 8.802 | 0.653 | 0.004 s | 0.002 s | 0.000 s |

Unfavourable to the proposed method, and not to be omitted:

- At 10M the guard is **2.444 s of the 3.379 s** first turn. The materialized view with full refresh finishes that turn in 1.018 s. The proposed scan is also higher (76,313,864 against 73,650,675) because the digest pass counts dirty-bucket rows again. The byte account goes the other way: 244.320 MB against 1,909.508 MB, of which 2.554 MB is the probe.
- At 10M, after the destination update, the guard is **0.988 s of the 1.175 s**. The full refresh is 0.156 s. Rows fall only from 18,418,273 to 15,341,426, because the repairs touch on the order of 650 partitions in each destination. Bytes fall from 276.167 MB to 57.674 MB.
- At 1M the same two turns are slower for the proposed method (0.177 s against 0.033 s; 0.105 s against 0.013 s) even though the byte account is smaller.

Favourable on this script, still only against full refresh:

- A delay-bound change is not a filter for either arm. The proposed method reuses closed partitions whose versions still match and recomputes the open window. At 10M, `t4` is 818,322 rows and 21.242 MB in 0.019 s, against a full refresh of 18,416,246 rows and 276.119 MB in 0.149 s. `t7` is the same shape at the narrower window.

## What the validity rule adds beyond filtering

Both arms filter a follow-up when the rule says the new question is a refinement of the stored one. The rule is what decides that a follow-up is a filter rather than a refresh. Three points are not implied by "the question looks narrower":

1. Snapshot identity is the version token, not the logical time. The token is the billing version and each selected destination's version on the stored specification's partition range `[h0 * 8, h1 * 8)`. A same-time insert bumps a version and both arms recompute. Equal `T` alone does not.
2. An hour cut is a filter only when both ends are integers and the window is half-open on the partition hour, `hour >= h0` and `hour < h1`. A non-integer, including a whole-number float, is refused. It is not applied by dropping whole hours.
3. A changed delay bound is not a filter. Closure is `event_ts + bound <= T`, and rows that were still waiting are not in the stored residue, so a tighter bound cannot be answered by deletion. The fixed 7-day window used by the partitioned baselines is clamped at partition 0: `p0 = max(0, (floor hour of T − 168) * 8)`. A small `T` does not index the tail of the version array.

On a follow-up the two arms therefore tie. On a bound change or a new snapshot they do not: the view recomputes every partition of the new specification, and the proposed method recomputes partitions whose own versions miss, then runs the guard. The guard's wall time is part of that difference, and on the first turn and on the destination-update turn at 10M it makes the proposed method slower than full refresh.

## Proposition

Let a specification `S` have integer hour bounds `S.h0`, `S.h1`, a destination set, a delay bound, and an optional amount threshold. Partition id is `hour * 8 + shard`. The hour window is half-open on that hour: a row is in range when `hour >= h0` and `hour < h1`. Events in hour `h` have timestamps in `[h, h+1)`, so an integer cut matches the timestamp. Any fixed history window is clamped at partition 0, `p0 = max(0, (int(T) - 168) * 8)`, and ends at `int(T) * 8`. A bound that is not an integer, including a float whose value is integral, is outside this proposition.

Let the snapshot token of `S` be the billing version of every partition in `[S.h0 * 8, S.h1 * 8)` together with the version of each destination in `S.dests` on that same range.

Let `R(S)` be the residue of `S` at logical time `T` under that token. A later specification `N` at the same `T` is answered by filtering `R(S)` when all of the following hold, and not otherwise:

1. `N.h0` and `N.h1` are integers.
2. `N.dests` is a subset of `S.dests`.
3. `S.h0 <= N.h0` and `N.h1 <= S.h1`.
4. `N.bound = S.bound`.
5. The amount threshold only tightens: it stays absent only if it was absent, and otherwise it does not decrease.
6. The snapshot token of `S` is unchanged.

Under those conditions every finding of `N` is a finding of `S` whose destination, hour, and amount still qualify, and every such finding of `S` still qualifies for `N`. The materialized view with full refresh and the proposed method both implement that filter, which is why the filtering turns tie. If any condition fails, the view recomputes the whole specification. The proposed method may still reuse a closed partition whose own source and destination versions match the cached entry. That reuse is a different rule, and the measurements above are what it costs against full refresh on this co-partitioned script, including the guard.

The token does not include the correlation key. Rewriting a key without bumping the partition version leaves the filter equal to the old residue and unequal to a fresh key join. The proposition does not claim otherwise.
