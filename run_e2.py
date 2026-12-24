"""E2: materialized view with full refresh vs the proposed system vs always-rerun.

Identical specifications, snapshots, and seeds are run on all three arms.
Agreement is exact residue equality with a fresh record-level execution
(the always-rerun arm). Costs are measured per turn.

Examples:
  python run_e2.py --n 1000000 --dests 2 --seeds 7,11,19 --sessions 2 --workers 4 \\
      --tag pre_fix --out revision/E2/e2.jsonl
  python run_e2.py --summarize revision/E2/e2.jsonl --md revision/E2/E2.md
"""
import argparse
import gc
import hashlib
import json
import multiprocessing as mp
import os
import platform
import resource
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC
from recon.mv_baseline import (
    AlwaysRerun, MaterializedViewFullRefresh, compare_residues, result_nbytes, session_script,
)

BANDWIDTH_BPS = 125e6
RTT_S = 0.001
ACCT_KEYS = (
    "rows_scanned", "rows_transferred", "bytes_transferred", "digest_bytes", "remote_calls",
    "digest_partitions", "digest_clean_partitions", "record_partitions", "cpu_s",
    "index_rows", "work_bytes_peak", "reused_partitions", "probe_bytes", "key_probes",
)
ARM_ORDER = ("mv_full_refresh", "proposed", "always_rerun")
ARM_LABEL = {
    "mv_full_refresh": "materialized view with full refresh",
    "proposed": "proposed",
    "always_rerun": "always_rerun",
}


def code_fingerprint():
    h = hashlib.sha256()
    for rel in ("recon/engine.py", "recon/systems.py", "recon/scoring.py"):
        h.update(open(os.path.join(ROOT, rel), "rb").read())
    return h.hexdigest()[:16]


def rss_mb(who=resource.RUSAGE_SELF):
    rss = resource.getrusage(who).ru_maxrss
    if sys.platform == "darwin":
        return rss / (1024 * 1024)
    return rss / 1024


def modeled_transfer_s(acct, workers):
    calls = acct.get("remote_calls", 0)
    return (acct.get("bytes_transferred", 0) + acct.get("digest_bytes", 0)) / BANDWIDTH_BPS + np.ceil(calls / workers) * RTT_S


def _jsonable(row):
    out = {}
    for k, v in row.items():
        if isinstance(v, np.floating):
            out[k] = float(v)
        elif isinstance(v, np.integer):
            out[k] = int(v)
        elif isinstance(v, np.bool_):
            out[k] = bool(v)
        else:
            out[k] = v
    return out


def make_arms():
    return {
        "mv_full_refresh": MaterializedViewFullRefresh(),
        "proposed": S.Proposed(),
        "always_rerun": AlwaysRerun(),
    }


def run_seed(n, n_dests, seed, sessions, workers, tag, fp):
    t_gen = time.perf_counter()
    W = G.generate(n, n_dests, seed=seed, sessions=sessions)
    gen_s = time.perf_counter() - t_gen
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    arms = make_arms()
    for arm in arms.values():
        arm.reset()
    rot = seed % len(ARM_ORDER)
    order = ARM_ORDER[rot:] + ARM_ORDER[:rot]
    ctx_mp = mp.get_context("fork")
    prev = None
    rows = []
    print(f"[E2] n={n:,} dests={n_dests} seed={seed} generated in {gen_s:.1f}s", flush=True)
    for k in range(sessions):
        T = W.t0 + k
        t_b = time.perf_counter()
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k else None
        prev = {name: st for name, st in E.install(snap, W.n_pid, prev, changed).items()}
        del snap
        build_s = time.perf_counter() - t_b
        changed_counts = {name: int(len(pids)) for name, pids in (changed or {}).items()}
        print(f"[E2] seed={seed} session={k} T={T} snapshot {build_s:.1f}s changed={changed_counts}", flush=True)
        pool = ctx_mp.Pool(workers)
        try:
            pool.map(int, range(workers))
            ctx = S.Ctx(pool, workers, T, W)
            prev_spec = None
            for turn_name, spec, kind in session_script(k, T, W.dest_names()):
                spec_refinement = bool(prev_spec is not None and S.is_refinement(spec, prev_spec))
                produced = {}
                for name in order:
                    t0 = time.perf_counter()
                    res, acct, info = arms[name].turn(spec, ctx)
                    wall = time.perf_counter() - t0
                    produced[name] = (res, acct, info, wall)
                fresh = produced["always_rerun"][0]
                truth = SC.truth_for_spec(W, spec, T, ctx.dest_index)
                for name in ARM_ORDER:
                    res, acct, info, wall = produced[name]
                    ag = compare_residues(res, fresh)
                    sc = SC.score(res, truth)
                    bytes_total = int(acct.get("bytes_transferred", 0) + acct.get("digest_bytes", 0))
                    row = dict(
                        record_type="turn", tag=tag, fingerprint=fp, n=n, n_dests=n_dests,
                        seed=seed, sessions=sessions, workers=workers, session=k, T=T,
                        turn=turn_name, turn_kind=kind, arm=name, arm_label=ARM_LABEL[name],
                        strategy=info.get("strategy"), maintenance=info.get("maintenance"),
                        spec_is_refinement=spec_refinement, same_snapshot_as_previous_turn=prev_spec is not None,
                        dests=list(spec.dests), h0=spec.h0, h1=spec.h1, bound=spec.bound,
                        amount_min=spec.amount_min, wall_s=wall,
                        bytes=bytes_total, result_bytes=result_nbytes(res),
                        modelled_transfer_s=float(modeled_transfer_s(acct, workers)),
                        changed_partitions=changed_counts if kind == "refresh_after_update" else None,
                        gen_s=gen_s, snapshot_s=build_s,
                        cls_f1=sc["cls_f1"], cls_precision=sc["cls_precision"], cls_recall=sc["cls_recall"],
                        false_missing=sc["false_missing"], n_truth=sc["n_truth"],
                    )
                    for key in ACCT_KEYS:
                        row[key] = acct.get(key, 0)
                    row["key_rematched"] = int(info.get("key_rematched", 0))
                    row["key_probes"] = int(info.get("key_probes", acct.get("key_probes", 0)))
                    row["probe_bytes"] = int(info.get("probe_bytes", acct.get("probe_bytes", 0)))
                    row["guard_s"] = float(info.get("guard_s", 0.0))
                    row.update(ag)
                    rows.append(_jsonable(row))
                    flag = "OK" if ag["agree_fresh"] else "DISAGREE"
                    print(
                        f"  {name:16s} {turn_name:20s} {str(info.get('strategy')):42s} {flag:9s} "
                        f"wall={wall:8.3f}s scan={int(acct.get('rows_scanned', 0)):12,d} "
                        f"bytes={bytes_total / 1e6:8.2f}MB probe={int(row['probe_bytes']) / 1e6:6.3f}MB "
                        f"guard={row['guard_s']:.3f}s reuse={int(acct.get('reused_partitions', 0))}",
                        flush=True,
                    )
                prev_spec = spec
        finally:
            pool.close()
            pool.join()
    summary = dict(
        record_type="seed_summary", tag=tag, fingerprint=fp, n=n, n_dests=n_dests, seed=seed,
        workers=workers, sessions=sessions, gen_s=gen_s,
        parent_rss_mb=rss_mb(), child_rss_mb=rss_mb(resource.RUSAGE_CHILDREN),
        turns=len(rows),
    )
    rows.append(summary)
    del W, arms, prev
    gc.collect()
    return rows


def write_rows(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a") as out:
        for row in rows:
            out.write(json.dumps(row) + "\n")


def run(args):
    fp = code_fingerprint()
    seeds = [int(s) for s in args.seeds.split(",") if s]
    header = dict(
        record_type="run", tag=args.tag, fingerprint=fp, argv=sys.argv, cwd=os.getcwd(),
        python=sys.version.split()[0], platform=platform.platform(),
        cpu_count=os.cpu_count(), mem_bytes=int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")),
        n=args.n, n_dests=args.dests, seeds=seeds, sessions=args.sessions, workers=args.workers,
        started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )
    t0 = time.perf_counter()
    write_rows(args.out, [header])
    for seed in seeds:
        write_rows(args.out, run_seed(args.n, args.dests, seed, args.sessions, args.workers, args.tag, fp))
    elapsed = time.perf_counter() - t0
    write_rows(args.out, [dict(
        record_type="run_finished", tag=args.tag, fingerprint=fp, n=args.n, n_dests=args.dests,
        seeds=seeds, wall_s=elapsed, parent_rss_mb=rss_mb(), child_rss_mb=rss_mb(resource.RUSAGE_CHILDREN),
    )])
    print(f"[E2] finished n={args.n:,} seeds={seeds} in {elapsed:.1f}s "
          f"parent_rss={rss_mb():.0f}MB child_rss={rss_mb(resource.RUSAGE_CHILDREN):.0f}MB", flush=True)


def _load(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _fmt_int(x):
    return f"{x:,.0f}"


def _fmt_mb(b):
    return f"{b / 1e6:.3f}"


def _fmt_s(x):
    return f"{x:.3f}"


def _append_guard_callout(lines, turns):
    tagged = [r for r in turns if r.get("tag") == "guard_fix" and r.get("arm") == "proposed" and r.get("turn") == "t1_initial"]
    if not tagged:
        return
    lines.append("## Drift-guard wall time on the first turn")
    lines.append("")
    lines.append("Superseded: `post_fix` proposed megabytes left out key probes that found nothing, so those byte columns matched `pre_fix`. The `guard_fix` `bytes` column includes probe bytes. `probe_bytes` is also reported on its own. `guard_s` is the wall time spent inside `drift_guard` on t1, mean over seeds 7, 11, and 19.")
    lines.append("")
    lines.append("| n | mean guard_s | mean turn wall_s | mean probe MB | mean bytes MB | mean key_probes | mean key_rematched |")
    lines.append("|---:|---:|---:|---:|---:|---:|---:|")
    for n in sorted({r["n"] for r in tagged}):
        sub = [r for r in tagged if r["n"] == n]
        lines.append(
            f"| {n:,} | {_fmt_s(_mean([r.get('guard_s', 0.0) for r in sub]))} | "
            f"{_fmt_s(_mean([r['wall_s'] for r in sub]))} | "
            f"{_fmt_mb(_mean([r.get('probe_bytes', 0) for r in sub]))} | "
            f"{_fmt_mb(_mean([r['bytes'] for r in sub]))} | "
            f"{_fmt_int(_mean([r.get('key_probes', 0) for r in sub]))} | "
            f"{_mean([r.get('key_rematched', 0) for r in sub]):.1f} |"
        )
    lines.append("")


def _append_fix_delta(lines, turns):
    """Side-by-side pre_fix and post_fix when both tags are in the jsonl."""
    tags = {r["tag"] for r in turns}
    if "pre_fix" not in tags or "post_fix" not in tags:
        return
    lines.append("## Pre-fix vs post-fix")
    lines.append("")
    lines.append("Post-fix is the same sessions after the reuse fixes in `recon/systems.py` (partial-hour rejection, snapshot version token, key repair before the residue is remembered). Pre-fix is the run taken before that edit. Means are over the same three seeds.")
    lines.append("")
    ns = []
    for r in turns:
        if (r["n"], r["n_dests"]) not in ns:
            ns.append((r["n"], r["n_dests"]))
    any_diff = False
    for n, n_dests in ns:
        lines.append(f"### n={n:,} destinations={n_dests}")
        lines.append("")
        lines.append("| arm | turn | pre rows | post rows | pre MB | post MB | pre agree | post agree | pre wall | post wall | post key_rematched |")
        lines.append("|---|---|---:|---:|---:|---:|---|---|---:|---:|---:|")
        pre = [r for r in turns if r["tag"] == "pre_fix" and r["n"] == n]
        post = [r for r in turns if r["tag"] == "post_fix" and r["n"] == n]
        turns_order = []
        for r in pre:
            if r["turn"] not in turns_order:
                turns_order.append(r["turn"])
        for turn in turns_order:
            for arm in ARM_ORDER:
                a = [r for r in pre if r["turn"] == turn and r["arm"] == arm]
                b = [r for r in post if r["turn"] == turn and r["arm"] == arm]
                if not a or not b:
                    continue
                pre_rows, post_rows = _mean([r["rows_scanned"] for r in a]), _mean([r["rows_scanned"] for r in b])
                pre_b, post_b = _mean([r["bytes"] for r in a]), _mean([r["bytes"] for r in b])
                pre_ok, post_ok = sum(r["agree_fresh"] for r in a), sum(r["agree_fresh"] for r in b)
                changed = (abs(pre_rows - post_rows) > 0.5 or abs(pre_b - post_b) > 1
                           or pre_ok != post_ok or len(a) != len(b))
                if changed:
                    any_diff = True
                rematch = _mean([r.get("key_rematched", 0) for r in b])
                lines.append(
                    f"| {ARM_LABEL[arm]} | {turn} | {_fmt_int(pre_rows)} | {_fmt_int(post_rows)} | "
                    f"{_fmt_mb(pre_b)} | {_fmt_mb(post_b)} | {pre_ok}/{len(a)} | {post_ok}/{len(b)} | "
                    f"{_fmt_s(_mean([r['wall_s'] for r in a]))} | {_fmt_s(_mean([r['wall_s'] for r in b]))} | "
                    f"{rematch:.1f} |"
                )
        lines.append("")
    if not any_diff:
        lines.append("Rows scanned, bytes, and agreement with fresh execution are unchanged by the reuse fixes on these co-partitioned sessions. Wall time can still move, because the fixed proposed system probes keys before it remembers a residue even when that probe rematches nothing.")
        lines.append("")


def summarize(path, md_path):
    rows = _load(path)
    turns = [r for r in rows if r.get("record_type") == "turn"]
    runs = [r for r in rows if r.get("record_type") == "run"]
    finished = [r for r in rows if r.get("record_type") == "run_finished"]
    seeds_meta = [r for r in rows if r.get("record_type") == "seed_summary"]
    tags = []
    for r in turns:
        key = (r["tag"], r["fingerprint"], r["n"], r["n_dests"])
        if key not in tags:
            tags.append(key)

    lines = []
    lines.append("# E2: materialized view with full refresh")
    lines.append("")
    lines.append("Conventional baseline that materializes the reconciliation result, filters it on eligible follow-ups, and recomputes the whole result after a change. The recompute is labeled **materialized view with full refresh**. The proposed system is the paper's system (adaptive comparison, partition reuse, follow-up filtering). **always_rerun** is the ablation that runs the same record-level comparison as the materialized view on every turn and keeps nothing. It is also the fresh execution used for agreement.")
    lines.append("")
    lines.append("Eligible follow-ups are refinements: the same snapshot, the same delay bound, a subset of destinations, a nested hour window, and an amount threshold that only gets stricter. A changed delay bound is not a refinement. A new snapshot (repairs plus the hour of destination updates that landed since the previous session) is not a refinement.")
    lines.append("")
    lines.append("Agreement is exact equality of `(dest, txn_id, class, partition, cents, service, merchant)` with always_rerun. The stored service on a source finding is the billing label used for grouping. The comparator does not read the destination service, so agreement on that field is not evidence the destination service matched. `cls_f1` is against the planted labels. `bytes` = row bytes transferred + digest bytes. Row bytes include key-probe bytes. `probe_bytes` is that probe portion alone: an 8-byte txn_id request per probed key, plus an 8-byte empty marker for each key that is absent. It is already inside `bytes`. Wall time is the whole turn. `guard_s` is only `drift_guard`. Modelled transfer time is bytes / 1 Gbit/s + 1 ms per remote call batched across workers; it is not a measured end-to-end time.")
    lines.append("")
    lines.append("## Commands")
    lines.append("")
    lines.append("Run from `the artifact root`.")
    lines.append("")
    lines.append("```")
    py = os.path.join(ROOT, ".venv", "bin", "python")
    if runs:
        for r in runs:
            argv = r["argv"]
            if argv and argv[0].endswith("run_e2.py"):
                argv = [py] + argv
            lines.append(" ".join(argv))
    else:
        lines.append(f"{py} run_e2.py --n 1000000 --dests 2 --seeds 7,11,19 --sessions 2 --workers 4 --tag pre_fix --out revision/E2/e2.jsonl")
    lines.append(f"{py} run_e2.py --summarize revision/E2/e2.jsonl --md revision/E2/E2.md")
    lines.append("```")
    lines.append("")
    fix_note = "revision/E6_E7_results.md was not present, so these numbers are from the engine as it stood when each run started (see fingerprint)."
    if os.path.exists(os.path.join(ROOT, "revision", "E6_E7_results.md")):
        fix_note = "revision/E6_E7_results.md is present. Runs are grouped by tag and by the fingerprint of engine.py, systems.py, and scoring.py."
    lines.append(fix_note)
    lines.append("")
    _append_guard_callout(lines, turns)
    lines.append("")

    for tag, fp, n, n_dests in tags:
        group = [r for r in turns if r["tag"] == tag and r["fingerprint"] == fp and r["n"] == n and r["n_dests"] == n_dests]
        seeds = sorted({r["seed"] for r in group})
        fin = [r for r in finished if r["tag"] == tag and r["fingerprint"] == fp and r["n"] == n]
        meta = [r for r in seeds_meta if r["tag"] == tag and r["fingerprint"] == fp and r["n"] == n]
        run_walls = [r["wall_s"] for r in fin]
        parent = max((r["parent_rss_mb"] for r in meta), default=None)
        child = max((r["child_rss_mb"] for r in meta), default=None)
        lines.append(f"## n={n:,} destinations={n_dests} tag={tag}")
        lines.append("")
        lines.append(f"Fingerprint `{fp}`. Seeds {seeds}. Workers {group[0]['workers']}.")
        if run_walls:
            parts = " + ".join(f"{w:.1f}s" for w in run_walls)
            lines.append(
                f"Run wall time {sum(run_walls):.1f}s"
                + (f" ({parts} across {len(run_walls)} process invocations)" if len(run_walls) > 1 else "")
                + f". Peak RSS parent {parent:.0f} MB, children {child:.0f} MB "
                "(macOS ru_maxrss high-water of one process, not a sum across seeds)."
            )
        lines.append("")
        turn_names = []
        for r in group:
            if r["turn"] not in turn_names:
                turn_names.append(r["turn"])
        lines.append("### Per arm and per turn (mean over seeds)")
        lines.append("")
        lines.append("| arm | turn | kind | agree | rows scanned | bytes (MB) | probe (MB) | wall (s) | guard (s) | strategy |")
        lines.append("|---|---|---|---|---:|---:|---:|---:|---:|---|")
        for turn in turn_names:
            for arm in ARM_ORDER:
                sub = [r for r in group if r["turn"] == turn and r["arm"] == arm]
                if not sub:
                    continue
                agree = sum(1 for r in sub if r["agree_fresh"])
                kind = sub[0]["turn_kind"]
                strat = sub[0]["strategy"]
                lines.append(
                    f"| {ARM_LABEL[arm]} | {turn} | {kind} | {agree}/{len(sub)} | "
                    f"{_fmt_int(_mean([r['rows_scanned'] for r in sub]))} | "
                    f"{_fmt_mb(_mean([r['bytes'] for r in sub]))} | "
                    f"{_fmt_mb(_mean([r.get('probe_bytes', 0) for r in sub]))} | "
                    f"{_fmt_s(_mean([r['wall_s'] for r in sub]))} | "
                    f"{_fmt_s(_mean([r.get('guard_s', 0.0) for r in sub]))} | {strat} |"
                )
        lines.append("")
        lines.append("### Initial materialization, follow-up, and refresh cost (mean over seeds)")
        lines.append("")
        lines.append("Follow-up sums the ordinary filtering turns. Refresh is split into the delay-bound turns and the destination-update turn. Bytes are MB. Wall is seconds.")
        lines.append("")
        lines.append("| arm | phase | turns | agree | rows scanned | bytes (MB) | probe (MB) | wall (s) | guard (s) |")
        lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|")
        phases = [
            ("initial_materialization", "initial materialization"),
            ("follow_up_filter", "follow-up (filter)"),
            ("refresh_bound", "refresh (delay bound)"),
            ("refresh_after_update", "refresh (destination update)"),
        ]
        for arm in ARM_ORDER:
            for kind, label in phases:
                # sum within a seed, then mean across seeds
                per_seed_rows, per_seed_bytes, per_seed_probe, per_seed_wall, per_seed_guard, agrees, nturns = [], [], [], [], [], [], []
                for seed in seeds:
                    sub = [r for r in group if r["arm"] == arm and r["seed"] == seed and r["turn_kind"] == kind]
                    if not sub:
                        continue
                    per_seed_rows.append(sum(r["rows_scanned"] for r in sub))
                    per_seed_bytes.append(sum(r["bytes"] for r in sub))
                    per_seed_probe.append(sum(r.get("probe_bytes", 0) for r in sub))
                    per_seed_wall.append(sum(r["wall_s"] for r in sub))
                    per_seed_guard.append(sum(r.get("guard_s", 0.0) for r in sub))
                    agrees.append(all(r["agree_fresh"] for r in sub))
                    nturns.append(len(sub))
                if not per_seed_rows:
                    continue
                lines.append(
                    f"| {ARM_LABEL[arm]} | {label} | {nturns[0]} | {sum(agrees)}/{len(agrees)} | "
                    f"{_fmt_int(_mean(per_seed_rows))} | {_fmt_mb(_mean(per_seed_bytes))} | "
                    f"{_fmt_mb(_mean(per_seed_probe))} | {_fmt_s(_mean(per_seed_wall))} | {_fmt_s(_mean(per_seed_guard))} |"
                )
        lines.append("")
        lines.append("### Ordinary filtering turns")
        lines.append("")
        filter_turns = [t for t in turn_names if any(r["turn"] == t and r["turn_kind"] == "follow_up_filter" for r in group)]
        tie_cells = 0
        tie_ok = 0
        both_agree = 0
        cells = 0
        for seed in seeds:
            for turn in filter_turns:
                mv = next(r for r in group if r["seed"] == seed and r["turn"] == turn and r["arm"] == "mv_full_refresh")
                pr = next(r for r in group if r["seed"] == seed and r["turn"] == turn and r["arm"] == "proposed")
                cells += 1
                if mv["rows_scanned"] == 0 and pr["rows_scanned"] == 0 and mv["bytes"] == 0 and pr["bytes"] == 0:
                    tie_ok += 1
                if mv["agree_fresh"] and pr["agree_fresh"]:
                    both_agree += 1
                if mv["rows_scanned"] == pr["rows_scanned"] and mv["bytes"] == pr["bytes"]:
                    tie_cells += 1
        lines.append(
            f"Filtering turns: {', '.join(filter_turns) or '(none)'}. "
            f"Cells (seed × turn): {cells}. "
            f"Materialized view and proposed both scan 0 rows and move 0 bytes on {tie_ok}/{cells}. "
            f"Their row and byte accounts are equal on {tie_cells}/{cells}. "
            f"Both agree with fresh execution on {both_agree}/{cells}."
        )
        lines.append("")
        if tie_ok == cells and cells:
            lines.append("On ordinary filtering turns the materialized view and the proposed system tie. Both answer by filtering the stored residue, so neither reads the sources. The always-rerun ablation does not tie with them: it scans the specification again. Wall times on these turns are the in-memory filter, not a source scan.")
        else:
            lines.append("On ordinary filtering turns the materialized view and the proposed system do not fully tie. The per-turn table is the record; a non-zero scan means that arm did not treat the turn as an eligible filter.")
        lines.append("")
        # refresh contrast
        lines.append("### Destination-update refresh, per seed")
        lines.append("")
        lines.append("| seed | changed partitions | mv rows | proposed rows | always-rerun rows | proposed reused partitions | mv agree | proposed agree |")
        lines.append("|---:|---|---:|---:|---:|---:|---|---|")
        for seed in seeds:
            subs = {arm: next((r for r in group if r["seed"] == seed and r["arm"] == arm and r["turn_kind"] == "refresh_after_update"), None)
                    for arm in ARM_ORDER}
            if subs["mv_full_refresh"] is None:
                continue
            ch = subs["mv_full_refresh"].get("changed_partitions") or {}
            ch_s = ", ".join(f"{k}={v}" for k, v in ch.items())
            lines.append(
                f"| {seed} | {ch_s} | {subs['mv_full_refresh']['rows_scanned']:,} | "
                f"{subs['proposed']['rows_scanned']:,} | {subs['always_rerun']['rows_scanned']:,} | "
                f"{int(subs['proposed'].get('reused_partitions') or 0):,} | "
                f"{subs['mv_full_refresh']['agree_fresh']} | {subs['proposed']['agree_fresh']} |"
            )
        lines.append("")
        bad = [r for r in group if not r["agree_fresh"]]
        if bad:
            lines.append(f"Disagreements with fresh execution: {len(bad)} turn-rows. First: arm={bad[0]['arm']} turn={bad[0]['turn']} seed={bad[0]['seed']} only_arm={bad[0]['n_only_arm']} only_fresh={bad[0]['n_only_fresh']}.")
        else:
            lines.append("Every arm agreed with fresh execution on every turn and every seed.")
        lines.append("")
        f1_min = min(r["cls_f1"] for r in group)
        lines.append(f"Minimum planted-label class F1 across arms, turns, and seeds: {f1_min:.4f}.")
        lines.append("")

    _append_fix_delta(lines, turns)
    lines.append("## Notes")
    lines.append("")
    lines.append("- The materialized view and always-rerun both call the record-level comparator (`ConvLocked`). Their refresh cost matches when the specification matches. The gap between them is the filtering turns, where the view does not scan.")
    lines.append("- The proposed system may also use bucket digests and may reuse closed partitions whose snapshot versions still match. A lower scan count on a refresh is only a win when that turn agrees with fresh execution.")
    lines.append("- Session 1's window ends one hour later than session 0, so the destination-update turn is a sliding 7-day (or current) window plus repairs, not a byte-for-byte repeat of the previous residue.")
    lines.append("- always_rerun agrees with fresh execution by construction: it is that execution.")
    lines.append("- Wall time is the measured turn time on this Mac, which is shared with other jobs. Rows scanned and bytes are exact accounts and do not move when the machine is busy.")
    lines.append("")
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(md_path) or ".", exist_ok=True)
    with open(md_path, "w") as f:
        f.write(text)
    print(f"[E2] wrote {md_path}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--dests", type=int, default=2)
    ap.add_argument("--seeds", default="7,11,19")
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", default="current")
    ap.add_argument("--out", default="revision/E2/e2.jsonl")
    ap.add_argument("--summarize", default=None, help="jsonl path; write the markdown and exit")
    ap.add_argument("--md", default="revision/E2/E2.md")
    a = ap.parse_args()
    if a.summarize:
        summarize(a.summarize, a.md)
        return
    run(a)
    summarize(a.out, a.md)


if __name__ == "__main__":
    main()
