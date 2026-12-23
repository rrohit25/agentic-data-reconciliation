# Code review: experiment harness (IEEE Access resubmission)

Hostile read of the reconciliation harness. The question for every finding is whether a number in the revision write-up is false, or whether a correctness claim the paper now depends on is false. Spark (`spark_recon.py`, `spark_e2.py`) and `revision/infra/` were left untouched; another pass owns them.

Reviewed: `recon/systems.py`, `recon/engine.py`, `recon/scoring.py`, `recon/gen.py`, `recon/mv_baseline.py`, `nl/structured.py`, `nl/suite.py`, `run_h1.py` (`validate_slots`, `execute_spec`, few-shot), `run_e1.py`, `run_e2.py`, `run_e3.py`, `run_e4.py`, `tests/test_reuse_correctness.py`, `tests/test_refinement.py`, and the result files named below.

No existing file was modified. Checks that execute code were run locally. The language model was not called. `revision/E1/cache.jsonl` was not deleted.

## Blocker

### B1. Out-of-catalog `execute` is scored as a correct clarification, and that is the entire slot-filling win

`run_h1.py:229-235` rewrites an `execute` object into `action="clarify"` when any destination is outside `nl.suite.DESTS`. `run_e1.py:169-180` then scores that **validator** action. `correct_clarification` is true when the validator action equals the gold action. `wrong_execution` is true only when the validator action is `execute`. A model that emitted `execute` with `billing` or `reporting` is therefore neither a wrong execution nor a missed clarification. It is a correct clarification.

`nl/structured.py:19` and `:32` restrict `dests` to the four live catalog ids, so the structured arm cannot emit the string that takes this path. The comparison credits slot filling for a failure mode the schema arm is not allowed to produce.

Recomputed from the stored raw JSON (no new model calls). "Genuine" means the raw object’s `action` already equals the gold action.

| Suite | Reported slot clarification | Of which the raw action was `execute` | Genuine slot | Genuine structured | Reported overall | Overall if rewrites are not credit |
|---|---:|---:|---:|---:|---|---|
| human, 0 shots | 4/29 | 4 (h11, h41, h50, h55) | 0/29 | 0/29 | 22 vs 18 | **18 vs 18** |
| human, 3 shots | 6/29 | 6 (h03, h11, h31, h50, h54, h55) | 0/29 | 0/29 | 26 vs 20 | **20 vs 20** |
| generated, 3 shots | 4/15 | 2 (a007, a012) | 2/15 | 2/15 | 128 vs 127 | **126 vs 127** |
| pilot, 3 shots | 0/3 | 0 | 0 | 0 | 7 vs 7 | unchanged |

Human shots=3 is the clearest case. All six “correct clarifications” in `revision/E1/RESULTS.md` are executions the validator rejected. h03’s raw object is `{"action":"execute","dests":["billing","warehouse"],...}` against a gold clarify (the request asks for a dollar total). Slot filling did not ask a clarifying question. After removing that credit, slot filling and structured output tie on both human settings, and structured output is ahead on the template suite (127 vs 126), which is the opposite of the sentence in `RESULTS.md`.

Refusals are not affected: the reported correct refusals already had raw `action="refuse"`.

**Why it matters.** `revision/E1/RESULTS.md` says structured output did not beat slot filling on clarification or on overall outcome. Those sentences are an artifact of `validate_slots`. The index is reproducible from the jsonl under this definition; the definition is the bug.

**Repro.**

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
export PYTHONPATH=.
.venv/bin/python - << 'PY'
import json, run_h1 as H
raw = open("revision/E1/human.jsonl")
for line in raw:
    r = json.loads(line)
    if r["shots"]==3 and r["method"]=="slot" and r["correct_clarification"] is True:
        txt = r["raw"]; i, j = txt.find("{"), txt.rfind("}")
        body = json.loads(txt[i:j+1])
        act, _ = H.validate_slots(r["raw"])
        print(r["id"], "raw", body["action"], body.get("dests"), "validator", act)
PY
```

**Fix.** Score the parsed model action before the catalog rewrite. An `execute` that names a non-catalog id is a wrong execution when gold is clarify or refuse, and a failed execution when gold is execute. Keep the validator as a gate on what may be run, and report “rejected by the catalog check” as its own count. Do not let that rejection satisfy `correct_clarification`.

### B2. `drift_guard` leaves the partition-local finding in place, so the repaired residue is not the key join

`recon/systems.py:67-68` selects only `MISSING` rows and unresolved orphans (`service == -1`). `systems.py:83` drops only those rows when the key is found on the other side. Any other class for the same `txn_id` stays. `systems.py:80-82` then appends a fresh key join, which can assign a different class to that same transaction. `systems.py:371` stores that mixture as `last_res`.

Reproduced with the E6 fixtures. One billing row in hour 10, one settlement row in hour 10 whose amount is 50 cents high, and a second settlement copy of the same `txn_id` in hour 20.

- Key join (`compare_rows` on the whole store): one finding, class `DUPLICATE` (2).
- `Proposed.turn`: two findings for txn `1000000007`, classes `ATTR_MISMATCH` (4) and `DUPLICATE` (2), both stamped with the source partition. `key_rematched` was 1.

The partition-local attribute mismatch was kept, and the guard added the duplicate from the key join. A scorer that uses `(dest, txn_id, class)` then has a false extra class. `tests/test_reuse_correctness.py` does not build this shape. E7b covers “missing here, the only copy is elsewhere,” which the guard does fix. It does not cover “a non-missing finding here, and another copy elsewhere.”

The partition cache makes it stick. `systems.py:357-359` stores the pre-guard slice. The next turn that misses the fast path concatenates that slice again. The guard runs again and, with the current mask, emits the same pair.

**Why it matters.** `revision/E6_E7_results.md` says the remembered residue is the key-repaired residue, and the proof says that set is what a later filter is allowed to reuse. The postcondition is false for this input. It does **not** move the E2 tables: those workloads are co-partitioned (`partition_drift=0`), duplicates are planted in the same hour, and post-fix `key_rematched` is 0 on every summarized cell. Planted-label F1 stays 1.0 there. The bug bites the adversarial / cross-partition claim, not the co-partitioned cost table.

**Repro.**

```bash
cd /Users/rohit/Desktop/reconciliation-experiments
export PYTHONPATH=.
.venv/bin/python - << 'PY'
from recon import engine as E, systems as S
from tests.fixtures import world as W
W.install([W.bill(7, 8000, 10, 0.3)],
          {"settlement": [W.settlement(7, 8050, 10), W.settlement(7, 8000, 20)]})
ctx = W.ctx(("settlement",))
spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=6.0)
got, _, info = S.Proposed().turn(spec, ctx)
n = E.STORES["billing"].version.shape[0]
ref, _ = E.compare_rows(E.STORES["billing"].slice(0, n, E.SRC_COLS),
                        E.STORES["settlement"].slice(0, n, E.DST_COLS),
                        E.TF["settlement"], 0, ctx.T, 6.0, None)
print("proposed", list(zip(got["txn_id"].tolist(), got["cls"].tolist())))
print("key join", list(zip(ref["txn_id"].tolist(), ref["cls"].tolist())), "rematched", info["key_rematched"])
PY
```

**Fix.** For each destination, once `K` is non-empty, drop every finding with that destination and a `txn_id` in `K`, whatever the class, then append the key-join residue. Add this fixture next to E7b and compare the full record `(dest, txn_id, class, pid, cents, service, merchant)`, not only the class triple. The E6 equality helper in `tests/test_reuse_correctness.py:26-27` ignores cents, partition, service, and merchant, so it would not have caught a field-only corruption.

## Major

### M1. “Correct execution” is set equality, so a wrong threshold, a wrong class list, and an empty window all score as correct

`run_e1.py:173-174` sets `correct_execution` when `execute_spec` returns the same `(destination, txn_id)` set as the gold spec. Class, threshold, delay, and window are not required to match. `revision/E1/RESULTS.md` publishes that count and does not publish exact spec match. Exact match is implemented (`run_e1.py:172`) and is much lower.

| Arm | Correct executions | Exact specs | Gap |
|---|---:|---:|---:|
| generated structured, 3 shots | 120/120 | 103/120 | 17 |
| generated slot, 3 shots | 119/120 | 101/120 | 18 |
| human structured, 3 shots | 18/26 | 12/26 | 6 |
| human slot, 3 shots | 18/26 | 12/26 | 6 |

The template gap is almost all a one-cent threshold. Gold for “over 250 dollars” is `25001` (`nl/suite.py:33`, and the prompt at `run_h1.py:80`). The model emits `25000`. Re-executed on a fresh `build_world()` (1,000,000 rows, seed 7): the October 5 window has 142,146 completed rows, **zero** rows at 25,000 cents and one at 25,001. Both specs return 26 ids. The sets match because this seed has no row on the boundary, not because the slot is right. The same pattern is `200001` vs `200000` (9 generated rows across both methods) and `100000` vs `100001`.

Empty gold sets are vacuous. Human h18 (“over $10,000”) has gold size 0. Both methods emit `1000000` instead of `1000001` and score correct at shots 0 and 3. Human h32 drops `attribute_mismatch`, gold size 0, and scores correct. Human h35 at shots 0 extends `h1` from 168 to 192 and adds `duplicate` and `incomplete_processing`; the snapshot ends at hour 168 and those classes add no ids, so 4 equals 4 and it scores correct.

A separate exact-match undercount sits in the other direction. `validate_slots` sorts destinations (`run_h1.py:232`). `gold_spec` does not (`run_h1.py:157-159`). Human h06’s gold order is `settlement, ledger, warehouse, payment_events`; the validator sorts it; execution matches (10,136 ids) and `exact` is false. That one lowers exact match. It does not inflate correct executions.

**Why it matters.** 120/120 and 119/120 in `RESULTS.md` are not “the specification was right.” On the template arm, 17 of the structured successes are the wrong cent. A dataset with a single transaction at exactly $250.00 flips them.

**Fix.** Publish exact spec match next to set match, and define set match only after normalizing destination and class order. For the paper’s execution number, count a threshold off-by-one as incorrect even when this seed’s set matches, or state in the same sentence that the metric is observational equivalence on seed 7 and give the exact-match denominator (`103/120`, not `120/120`).

### M2. The materialized-view baseline treats `T` as the snapshot. A same-`T` update serves a stale residue

`recon/mv_baseline.py:44` reuses the stored residue when `self.T == ctx.T` and the spec is a refinement. It does not look at partition versions. `Proposed` was changed so that `T` is not identity (`systems.py:320-321`, `snapshot_token` at `systems.py:112-117`). The baseline did not get that check. `CDCRules` has the same hole: `systems.py:249` refreshes only when `refreshed_T != ctx.T`.

Reproduced. Materialize “settlement, hours [0, 30)” with txn 31 missing. Insert the matching settlement row and bump that partition’s version, leaving `T` at 48. Narrow to hour 10.

- MV strategy `filter_materialized_result`, still class `MISSING`.
- Fresh `ConvLocked` on the same spec: empty. The row matches.

`run_e2.py` advances `T` exactly when it installs a snapshot (`T = W.t0 + k`), so this path is not taken and the published `agree` column stays true. The E2 prose still says a new snapshot is not a refinement. The code implements “a new `T`.” E7a is the case the paper just fixed for `Proposed`, and the baseline fails it.

`MaterializedViewFullRefresh.__init__` also does not call `reset`. The first `turn` without `reset` raises `AttributeError` on `self.ready`. `run_e2.py:102-103` does call `reset`, so the E2 run is fine. `Proposed` and `CDCRules` reset from `__init__`. The baseline should too.

**Fix.** Gate the filter on `snapshot_token` for the stored spec’s destinations and partition range, the same token `Proposed` stores. Call `reset` from `__init__`. Add the E7a fixture against `MaterializedViewFullRefresh` and require `agree_fresh` to fail closed.

### M3. Unsuccessful key probes are omitted from the byte account, so the post-fix cost table matches the pre-fix table by construction

`systems.py:367-379`. `drift_guard` always charges the key probe inside `gacct` (`systems.py:74-75`), including true missings whose lookup finds nothing and therefore leaves `rematched == 0`. `Proposed.turn` copies those bytes into the published account only when `gacct["rematched"]` is non-zero. The comment says this is so co-partitioned runs keep their transfer totals.

They do. Re-aggregated `revision/E2/e2.jsonl` for post-fix, n=1,000,000, 2 destinations, fingerprint `900cd5dbf9aaf0f1` (this tree’s fingerprint of `engine.py`, `systems.py`, `scoring.py`):

| Arm | Turn | Mean rows | Mean MB | agree | `key_rematched` |
|---|---|---:|---:|---:|---:|
| proposed | t1 | 3,814,681.333 | 12.099 | 3/3 | 0 |
| proposed | t4 | 81,717 | 2.120 | 3/3 | 0 |
| proposed | t5 | 594,074.667 | 3.310 | 3/3 | 0 |

`E2.md` prints those means with `{x:,.0f}`, which rounds to the integers in the table. Every post-fix cell agrees with fresh execution. Minimum planted-label class F1 is 1.0 across 126 post-fix turn-rows. Row and byte columns are identical to pre-fix. Wall time is not: proposed t1 goes from 0.050 s to 0.428 s at 1M and from 1.140 s to 5.316 s at 10M. That is the probe. The byte column, which is what a cost table usually cites, does not include it.

**Why it matters.** A reader who compares pre-fix and post-fix megabytes will conclude the repair was free. `E2.md` says wall time moved and bytes did not. The byte number is still an incomplete cost of the repaired system. On a 10M run the unsuccessful probes are key lookups of every true missing; they are not zero.

**Fix.** Always add `gacct["bytes_transferred"]` and `gacct["remote_calls"]`, and report `key_probes` separately from `key_rematched`. Recompute the post-fix MB column. Do not describe the byte account as unchanged unless the probe bytes are in a column of their own.

## Minor

### m1. Whole-number floats pass `hour_aligned` and then the turn crashes. A partial hour returns an empty residue

`systems.py:99-109` treats `10.0` as aligned (`float.is_integer`) and `10.5` as not. `Spec.pid_range` then yields floats. `Proposed.turn` calls `src.rows(p0, p1)` (`systems.py:331`, `engine.py:35-36`) and NumPy raises `IndexError` on a float slice. A partial-hour spec returns an empty residue with strategy `unsupported` (`systems.py:316-318`). The timestamp-correct answer for the E6b fixture is `{txn 12 missing}`. The empty residue is a refusal only if the caller reads `strategy`. `ConvLocked` on the same `10.5` spec raises `TypeError` inside `range`. Neither arm computes the cut.

Paper sessions use Python ints, so E2 does not hit this. The E6b test accepts the refusal. It is still a bad failure mode: one non-integer is a tagged empty result, the neighboring integer-valued float is an exception.

**Fix.** Reject anything that is not a Python `int` or a NumPy integer, before any slice. Keep the refusal, but do not return a residue that `score()` will treat as a perfect empty answer (precision 1.0 when there are no findings, `scoring.py:39`).

### m2. `service` is stored on the residue and is not compared. Agreement on that field does not mean the destination agreed

`engine.py:115` classifies amount, currency, state, and merchant. Service is absent. Source findings copy the source service (`engine.py:131`). Orphans get `service = -1` (`engine.py:136`). A destination row whose service is 9 against a source service of 3 produces no finding. `compare_residues` still compares the service column (`mv_baseline.py:101-120`). Both arms copy the same source value, so they agree even when the destination service is wrong. The same is true of the merchant **value** on a source finding: the class records a merchant mismatch, the stored merchant is the source merchant.

Cents do round-trip. On 2,000,000 lognormal amounts (the generator’s distribution, seed 7, max 6,654,975 cents) `rint(cents/100*100)` recovered every cent, including the ledger sign flip. That part of the residue is sound. The multiset check is a real multiset check: a reversed full record compares equal, a duplicate row does not, and a disagreeing pair returns `n_only_arm` / `n_only_fresh` without raising.

**Fix.** Either compare service or stop describing the agreement tuple as evidence that service was reconciled. Say the stored service is the source label used for grouping.

### m3. The fixed 7-day window is not clamped, so `T < 168` indexes partitions from the end of the array

`PartitionedFixed` (`systems.py:189`) and `CDCRules` (`systems.py:252`) set `p0 = (int(T) - HISTORY_HOURS) * SHARDS`. On the E6 fixture `T=48`, that is `-960`. CDC then does `version[-960]` and raises `IndexError` (array length 448). On a full workload a small negative `p0` is a legal NumPy index and silently reads the last partitions. E2 starts at `T=168`, so `p0 >= 0` and the published runs are safe.

**Fix.** `p0 = max(0, (int(T) - HISTORY_HOURS) * SHARDS)`.

### m4. Digest `rows_scanned` counts dirty-bucket rows twice

`engine.py:176` counts every row in the slice. `engine.py:232` adds the dirty-bucket rows again. Proposed t1 at 1M scans 3,814,681 against the record arms’ 3,682,346. The difference is that second pass, not extra partitions. It makes the proposed scan look larger, so it does not inflate the cost win. The byte win (12.099 MB vs 95.462 MB) is the transfer account, which does not double-count in the same way. Say so if the paper quotes scan counts as distinct rows.

### m5. Follow-up history is the frozen gold specification

`run_e1.py:73-78` and `:92-96`. `pilot_fu` is “Same check, but only transactions over $500” with the assistant turn set to the gold JSON of h01. Both methods then emit the exact follow-up spec (`amount_min_cents=50001`) and score correct. That item is one of the six pilot executions. `run_e3.py:54` does the same for every later turn: the assistant string is `history_assistant(gold)`, not the model’s own previous answer. Both arms see it, so the paired comparison is fair. It is not a measurement of follow-up competence. The pilot write-up says the history is frozen gold; `RESULTS.md` does not, and it still counts the item inside 6/6.

Few-shot text overlap is not the leak. The pool excludes test strings. Identical gold inside the three selected shots is 2/120 on the template suite and 0/26 on the human suite. 13/120 template items do have a selected shot with the same destinations, window, classes, and delay. That is ordinary in-distribution few-shot, and it is not what produces 120/120 (see M1).

**Fix.** For any follow-up number in the paper, either give both arms the model’s own previous answer or mark the turn as oracle history and drop it from the execution count.

### m6. Human gold disagrees with itself on “today” / “October 8”

h07, h13, and h33 are gold `clarify` because 8 October is outside the snapshot. h26 (“October 7 through today”) is gold `execute` on `[144, 168)`. h35 (“October 1 through October 8”) is gold `execute` on `[0, 168)`. Both models execute h26 and are marked wrong at shots 0 and 3. At shots 0, both models execute h35 with `h1=192` and score correct (M1). The labels are usable only if the paper says “today” is clarify and “through October 8” means the snapshot end. Right now those are different rules.

## What the published numbers actually are

**`revision/E1/RESULTS.md`.** Every count in the index matches `metric_block` on the jsonl (pilot 20 rows, human 240, generated 280). The counts are the wrong quantities: B1 and M1. No model was re-called. One gold-versus-off-by-one pair was re-executed on a fresh 1e6 world and the sets were equal.

**`revision/E2/E2.md`.** Post-fix fingerprint `900cd5dbf9aaf0f1` is the fingerprint of the current `engine.py`, `systems.py`, and `scoring.py`. Re-aggregation of `revision/E2/e2.jsonl` matches the printed means after `{:,.0f}` rounding. Zero post-fix disagreements with fresh execution. Minimum class F1 is 1.0. Those facts are about co-partitioned data and about agreement with `ConvLocked`, which is also what `always_rerun` is (`mv_baseline.py:67-69`). Agreement of `always_rerun` with “fresh” is true by construction; the independent check is the planted-label F1, and that is 1.0. The byte columns omit the probe (M3). The same-`T` hole (M2) is not exercised by this runner. Pre-fix rows use fingerprint `db10c9450caee5bc` and cannot be reproduced from this tree.

**`revision/E4/E4.md`.** Re-ran the 100,000-row, seed-7, T=168 ledger comparison in memory, without writing `revision/E4/`. Control class F1 is 1.0, 668 findings, 0 false missings, and the class counts match the table (375 / 84 / 84 / 83 / 42 / 0). Faulty sign +1: F1 `0.013437430501094425`, precision `0.0067716628325370145`, recall `0.8592814371257484`, 84,191 rows only in the faulty residue, 94 only in the correct residue, incorrect-transformation count 84,199. The sign error is classified as a negation (`engine.py:114`, `dc == -sc`), which is what the write-up claims. The gate’s four outcomes match the code in `run_e4.py:130-159`. `validate_slots` really does execute a ledger spec and a settlement spec with no sign in the JSON, and clarifies `gl_postings`.

**`revision/E6_E7_results.md`.** `pytest tests/test_reuse_correctness.py`: 14 passed in 0.10 s. `revision/refinement_before.json` and `revision/refinement_after.json` are byte-identical (25 safe, 0 mismatches, 23 unsafe, 0 unsafe accepted, 991 missed rows, 0 extra rows). That test compares `(dest, txn_id, class)` to `ConvLocked`, not to a key join, and it does not contain B2. The closed-partition argument for a bound change is consistent with `unsafe_naive_wrong` of 0 on the 8 bound pairs, and with E2 agreement on t4 and t7.

## Verified as correct

- Hour windows in the generator and the spec filter are half-open on the partition hour: `hour >= h0` and `hour < h1` (`systems.py:38-39`). Events are `hour + U[0,1)`, so an integer hour cut matches the event timestamp. Closure is `event_ts + bound <= T` in both the engine (`engine.py:101`) and `truth_labels` (`gen.py:153`). A partition is cached only when its hour is strictly below `floor(T - bound)`, which is enough for every event in that hour to be closed under that bound and under any smaller bound. Widening the bound moves the old closed hours into the open record pass (`systems.py:353-355`). I did not find an off-by-one that flips missing versus waiting inside a cached hour on this generator.
- `split_ranges(0, n, k)` covered `[0, n)` with no gaps or overlaps for `n < 400` and `k < 30`.
- The fast path requires the version token of the cached spec, not only `T` (`systems.py:321`). Narrowing replaces `last_res` with the filtered residue and retargets the token at the narrower range. A version bump inside that range misses the fast path. E7a’s same-`T` insert is a token miss. The E6c counterexample (mutate `txn_id` and do not bump the version) still reuses, and the write-up correctly calls that a contract hole rather than a fixed bug.
- `is_refinement` rejects a bound change, a wider window, an added destination, and a looser amount (`systems.py:93-96`). `group_by` is ignored. In `run_perf.py` the group-by turn is the same row set plus an aggregation done after `turn`, so ignoring it does not change the residue. It would be wrong if grouping ever changed which rows are findings.
- Planted classes match the comparator’s precedence on co-partitioned data: duplicate before state, predecessor state as incomplete, failed/refunded or a 100× / 1/100× / negation as a bad transform, other amount or currency or merchant differences as attribute mismatch. E2 and the E4 control both score class F1 1.0 against `truth_for_spec`, which does not call the engine.
- `compare_residues` is a real sorted multiset of `(dest, class, txn_id, pid, cents, service, merchant)`. Permutations agree. Duplicates do not.
- E1 cache keys include the full payload (model, seed, messages, and `response_format`). Slot and structured do not share completions. Temperature 0 and seed 0 are the same on both arms (`nl/structured.py:57-58`, `run_h1.py:203`). Completed jsonl rows are not re-scored if the scorer changes; the numbers above were recomputed from stored fields and, for one pair, from `execute_spec`.
- The MV / always-rerun baseline is the record-level comparator with predicate pushdown, not a weakened digest. Always-rerun discards state every turn. The MV filters a refinement and full-refreshes otherwise, and on the E2 script that refresh really happens for the bound changes and the next snapshot. That is a fair full-refresh baseline. It is not an incremental partitioned view, and the paper’s name for it says so. The hole is M2, not a quietly weaker join.
- Structured decoding adds `response_format` and does not change temperature, seed, or the message list (`nl/structured.py:90-100`). That part of the arm is fair. The unfairness is B1, on the scorer side.

## What was run

- `pytest tests/test_reuse_correctness.py`: 14 passed, 0.10 s, using the existing pytest in the discord-signal-trader environment named by `E6_E7_results.md`. No packages installed.
- In-process probes: residue multiset, float-hour crash, partial-hour empty result, `split_ranges`, cent round-trip, cross-partition duplicate (B2), same-`T` MV staleness (M2), CDC negative partition index (m3), service-only change, digest line inspection.
- Re-aggregation of `revision/E2/e2.jsonl`. The 10M jobs were not re-executed.
- E1 jsonl recount and raw-action recount. One `execute_spec` pair on a fresh 1e6 world.
- E4 ledger control and faulty-sign comparison at n=100,000, seed 7, in memory. `revision/E4/` was not rewritten.
- Not run: language-model calls, the 10M E2 matrix, `run_e1.py` end to end, Spark, anything under `revision/infra/`.
