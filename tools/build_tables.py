#!/usr/bin/env python3
"""Rebuild the revision result tables from approved run files.

Historical emulator and Spark tables stay as audited in the manuscript.
This script recomputes the tables that depend on the post-review runs:
structured output (7B), the materialized-view comparison, catalog faults,
the reuse suite counts recorded in the current result file, and the E8
10M cloud run. It writes generated/revision_tables.tex and
TABLE_SOURCES.md with a sha256 for every source file.
"""

from __future__ import annotations

import math
import re
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "generated"
SOURCES_MD = ROOT / "TABLE_SOURCES.md"

APPROVED = [
    'tools/feedback_study.py',
    'tools/check_feedback.py',
    'tools/cluster_checks.py',
    'revision/feedback/turns.jsonl',
    'revision/feedback/metadata.json',
    'revision/feedback/summary.json',
    'revision/feedback/pairs.json',
    'revision/feedback/sensitivity.json',

    "checked_planner.py", "tests/test_checked.py", "revision/window/checked.log",
    "run_sql_pair.py","score_sql_pair.py","revision/paired/replies.jsonl",
    "revision/paired/summary.json","revision/paired/protocol.md",
    "revision/paired/protocol.sha256",
    "revision/window/cloud/source_before/recon/engine.py",
    "revision/window/cloud/source_before/recon/mv_baseline.py",
    "revision/window/cloud/e8_e8_aligned_10m_s7_seed7.completion.json",
    "revision/window/cloud/e8_e8_aligned_10m_s7_seed7.jsonl",
    "revision/window/cloud/e8_e8_aligned_10m_s8_seed8.completion.json",
    "revision/window/cloud/e8_e8_aligned_10m_s8_seed8.jsonl",
    "revision/window/cloud/e8_e8_aligned_10m_s9_seed9.completion.json",
    "revision/window/cloud/e8_e8_aligned_10m_s9_seed9.jsonl",

    "revision/window/paired.json",
    "revision/window/spark1m_before_digest.jsonl",
    "revision/window/replay.json",
    "revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl",
    "tools/replay_conversations.py",
    "tools/check_conversation_results.py",
    "tools/run_outside_30b.py",
    "revision/window/replay30.json",
    "revision/E3_kit/incoming_results/e3_qwen3_30b_a3b.jsonl",
    "revision/E3_kit/incoming_results/qwen3_transport.jsonl",
    "revision/E3_kit/incoming_results/qwen3_run.json",
    "revision/E3_kit/incoming_results/conversation_check.json",
    'revision/window/ref48.json',
    'revision/window/ref300.json',
    'revision/window/suite.log',
    'revision/window/spark1m.jsonl',
    'revision/window/spark1m_summary.json',
    'revision/window/e2.jsonl',
    'revision/window/ivm_local.jsonl',
    'revision/window/drift.jsonl',
    "revision/E1/human.jsonl",
    "revision/E1/template.jsonl",
    "revision/E1/pilot.jsonl",
    "revision/E1/RESULTS.md",
    "revision/E1/LARGER_MODEL_FAIRNESS.md",
    "revision/E1/cap4096_json/human.jsonl",
    "revision/E1/cap4096_json/template.jsonl",
    "revision/E1/cap4096_json/run_manifest.json",
    "revision/E2/e2.jsonl",
    "revision/E2/MV_COMPARISON.md",
    "revision/E2/E2.md",
    "revision/E4/e4.jsonl",
    "revision/E4/E4.md",
    "revision/E6_E7_results.md",
    "revision/refinement_guard_fix.json",
    "revision/infra/runs/E8_10M_SUMMARY.md",
    "revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.jsonl",
    "revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.completion.json",
    "revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.jsonl",
    "revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.completion.json",
    "revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.jsonl",
    "revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.completion.json",
    "revision/E3_kit/incoming_results/E3_RESULTS.md",
    "revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl",
    "results/perf.jsonl",
    "results/spark.jsonl",
    "results/spark_gcp.jsonl",
    "results/spark_gcp_large.jsonl",
    "results/h4.jsonl",
    "results/h4_large.jsonl",
    "results/h4_robust.jsonl",
    "results/adversarial.jsonl",
    "results/datadiff.jsonl",
    "results/scaling.jsonl",
    "results/h1_qwen.jsonl",
    "results/h1_human_qwen.jsonl",
]

HISTORICAL_NOTE = {
    "results/perf.jsonl": "Tables A1--A4 (planted counts, turn-1 ratios, follow-ups, latency). Audited; not rewritten by this script.",
    "results/scaling.jsonl": "Figure 5 worker sweep, seed 7, three systems.",
    "results/spark.jsonl": "Tables A5--A6 and Figure 6, historical single-host Spark, seed 7. The earlier digest implementation precludes a comparison of strategy runtimes.",
    "results/spark_gcp.jsonl": "Historical only, omitted from manuscript. Warm 1M and retail rows, seed 7.",
    "results/spark_gcp_large.jsonl": "Historical only, omitted from manuscript. 10M rows, seed 7, sessions 0 and 1.",
    "results/h4.jsonl": "Table A7 medium bound sweep.",
    "results/h4_large.jsonl": "Table A7 large bound sweep.",
    "results/h4_robust.jsonl": "Table A8 heavy tail, seeds 7, 8, and 9.",
    "results/adversarial.jsonl": "Drift paragraph and Figure 2.",
    "results/datadiff.jsonl": "Table A9.",
    "results/h1_qwen.jsonl": "Tables A10--A12, qwen2.5-coder generated suite. Other model files are the same study.",
    "results/h1_human_qwen.jsonl": "Table A13 author-written suite. Not the structured-output rescore.",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: Path):
    rows = []
    with path.open() as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def pct(num, den):
    return f"{num}/{den}"


def e1_block(rows, suite, model, shots, method):
    chosen = [
        r for r in rows
        if r.get("suite") == suite and r.get("model") == model
        and r.get("shots") == shots and r.get("method") == method
        and r.get("score_version") == 2
    ]
    if not chosen:
        raise SystemExit(f"no score_version 2 rows for {suite} {model} shots={shots} {method}")
    execute = [r for r in chosen if r.get("gold_action") == "execute"]
    clarify = [r for r in chosen if r.get("gold_action") == "clarify"]
    exact = sum(1 for r in execute if r.get("exact_spec") is True)
    raw_clar = sum(1 for r in clarify if r.get("raw_action") == "clarify")
    overall = sum(1 for r in chosen if r.get("overall_correct") is True)
    result_set = sum(1 for r in execute if r.get("result_set_match") is True)
    return {
        "n": len(chosen),
        "n_exec": len(execute),
        "n_clar": len(clarify),
        "exact": exact,
        "raw_clar": raw_clar,
        "overall": overall,
        "result_set": result_set,
    }


def mean(xs):
    return statistics.fmean(xs)


def e2_means(rows):
    turns = [r for r in rows if r.get("record_type") == "turn" and r.get("tag") == "window_fix"]
    if len(turns) != 126:
        raise SystemExit(f"expected 126 window_fix turns, found {len(turns)}")
    grouped = defaultdict(list)
    for row in turns:
        grouped[(row["n"], row["arm"], row["turn"])].append(row)
    out = {}
    for key, group in grouped.items():
        if sorted(g["seed"] for g in group)!=[7,11,19] or any(not math.isfinite(g["wall_s"]) or g["wall_s"]<0 for g in group):
            raise SystemExit(f"{key} has {len(group)} seeds")
        if any(g.get("agree_fresh") is not True for g in group):
            raise SystemExit(f"agree_fresh failed for {key}")
        out[key] = {
            "index": mean(g["index_rows"] for g in group),
            "rows": mean(g["rows_scanned"] for g in group),
            "mb": mean(g["bytes"] for g in group) / 1e6,
            "probe_mb": mean(g.get("probe_bytes") or 0 for g in group) / 1e6,
            "wall": mean(g["wall_s"] for g in group),
            "guard": mean(g.get("guard_s") or 0 for g in group),
            "f1": min(g["cls_f1"] for g in group),
        }
    if len(out)!=42 or len({r["fingerprint"] for r in turns})!=1: raise ValueError("E2 mixed or missing")
    if min(v["f1"] for v in out.values()) < 1.0:
        raise SystemExit("window_fix class F1 below 1")
    return out


def fmt_int(value):
    return f"{int(round(value)):,}"


def fmt_mb(value):
    return f"{value:.3f}"


def fmt_s(value):
    return f"{value:.3f}"


def e8_rows():
    """Verify the original row files against both the code and their completion records."""
    core = sorted([ROOT/"spark_recon.py", ROOT/"spark_e2.py"] + list((ROOT/"recon").rglob("*.py")))
    h = hashlib.sha256()
    for path in core:
        h.update(path.relative_to(ROOT).as_posix().encode() + bytes(1))
        # The two local fixes postdate the distributed benchmark.
        rel = path.relative_to(ROOT).as_posix()
        measured = ROOT/"revision/window/cloud/source_before"/rel if rel in (
            "recon/engine.py", "recon/mv_baseline.py") else path
        h.update(measured.read_bytes())
    launcher = hashlib.sha256((ROOT/"revision/infra/e8_preflight_launch.py").read_bytes()).hexdigest()
    arms = {"full_batch", "conv_locked", "always_rerun", "mv_full_refresh", "proposed_record", "proposed"}
    turns = ["t1_initial","t2_narrow_amount","t3_narrow_dest","t4_delay_bound",
             "t5_after_update","t6_narrow_hours","t7_tighter_bound"]
    if h.hexdigest() != "1a6f904c10b5675b575a8e59dbb63f8324050c3c060464d5bd6566d046517969":
        raise ValueError("The archived Spark driver or reconciliation source differs from the benchmark.")
    by_seed = {}
    for seed in (7, 8, 9):
        run_id = f"e8_aligned_10m_s{seed}"
        base = ROOT/"revision/window/cloud"/f"e8_{run_id}_seed{seed}"
        path = base.with_suffix(".jsonl")
        c = json.loads(base.with_suffix(".completion.json").read_text())
        b = c["benchmark"]
        if (c["run_id"] != run_id or c["seed"] != seed or c["status"] != "PASSED"
            or c["code_sha256"] != h.hexdigest() or c["launcher_sha256"] != launcher
            or c["jsonl_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
            or not c["promote_next_seeds"] or any(c["residue_mismatches"].values())
            or not (c["rows"] == c["unique_rows"] == c["expected_rows"] == 42)
            or (b["cdc"], b["sessions"], b["n"], b["n_dests"], b["executors"]) != ("kafka",2,10000000,4,4)
            or not b["e2_script"] or set(c["arm_order"]) != arms or len(c["arm_order"]) != 6):
            raise ValueError(f"Invalid completion for {seed}")
        rows = load_jsonl(path)
        if len(rows) != 42 or {(r["system"],r["turn"],r["session"]) for r in rows} != {
                (a,t,int(i>=4)) for a in arms for i,t in enumerate(turns)}:
            raise ValueError(f"Incomplete seed {seed}")
        for r in rows:
            if (r["run_id"] != run_id or r["seed"] != seed or r["n"] != 10000000 or r["n_dests"] != 4
                or r["arm_order"] != c["arm_order"] or r["arm_order"][r["arm_position"]] != r["system"]
                or set(r["observed_executor_hosts"].split(",")) != {"e8-w1","e8-w2","e8-w3","e8-w4"}
                or r["os_page_cache"].count("=dropped") != 5 or r["executors"] != 4
                or r["agree_fresh"] is not True or r["cls_f1"] != 1.0 or r["n_only_fresh"] or r["n_only_arm"]
                or r["n_result"] != r["n_fresh"] or r["wall_s"] <= 0
                or any(not math.isfinite(r[k]) or r[k]<0 for k in ("wall_s","input_bytes","input_records","shuffle_read_bytes"))):
                raise ValueError(f"Invalid observation in {seed} {r['system']} {r['turn']}")
        for arm in ("proposed", "proposed_record"):
            ar = [r for r in rows if r["system"] == arm]
            if sum(r.get("index_rows",0) for r in ar) <= 0 or sum(r.get("kafka_records",0) for r in ar) <= 0:
                raise ValueError(f"Missing index or change stream in {seed} {arm}")
        by_seed[seed] = rows
    return by_seed


def e8_cell(by_seed, arm, turn, field):
    vals = []
    for seed, rows in by_seed.items():
        match = [r for r in rows if r["system"] == arm and r["turn"] == turn]
        if len(match) != 1:
            raise SystemExit(f"{arm} {turn} seed {seed}: {len(match)} rows")
        vals.append(match[0][field])
    return vals


def tex_escape(text):
    return text.replace("_", r"\_")


def main_numbers(text):
    # Preserve the legacy study IDs internally. The earlier results are now Appendix A.
    return re.sub(r"\\setcounter\{table\}\{(\d+)\}",
                  lambda m: r"\setcounter{table}{" + str(int(m[1])-14) + "}",text)


def paired_tex():
    import subprocess, sys, numpy
    if sys.version_info[:2] != (3,11) or numpy.__version__ != "2.4.6":
        raise RuntimeError("Use CPython 3.11 and requirements-local.txt to regenerate the snapshot.")
    computed = subprocess.check_output([sys.executable, "score_sql_pair.py",
        "revision/paired/replies.jsonl"], cwd=ROOT)
    if json.loads(computed) != json.loads((ROOT/"revision/paired/summary.json").read_text()):
        raise ValueError("Archived SQL summary differs from offline scoring")

    scores = json.loads((ROOT/"revision/paired/summary.json").read_text())
    replies = load_jsonl(ROOT/"revision/paired/replies.jsonl")
    if scores["gold_execution_checks"] != 146 or len(replies) != 400:
        raise ValueError("Incomplete SQL control")
    keys = {(r["suite"],r["id"],r["arm"]) for r in replies}
    if len(keys) != 400 or len({r["digest"] for r in replies}) != 1:
        raise ValueError("Duplicate or mixed paired run")
    rows = []
    for name,suite,n in (("Author","human",60),("Template","generated",140)):
        d = scores["suites"][suite]
        if d["both"]+d["slots_only"]+d["sql_only"]+d["neither"] != n:
            raise ValueError("Paired outcomes do not sum to suite size")
        for arm in ("slots","sql"):
            ids = {i for s,i,a in keys if s==suite and a==arm}
            if len(ids)!=n or any((suite,i,other) not in keys for i in ids for other in ("slots","sql")):
                raise ValueError("Unpaired responses")
            if d["n_"+arm]!=n or d["both"]+d[arm+"_only"]!=d[arm+"_exact"]:
                raise ValueError("Paired counts disagree")
        vals = [d[k] for k in ("slots_exact","sql_exact","slots_only","sql_only","slots_result","sql_result")]
        rows.append(" & ".join(map(str,[name,n]+vals)))
    return table(27, "Matched grammar control. Snapshot seed 7, model seed 0. Rebuild the snapshot with CPython 3.11 and NumPy 2.4.6 for key-set scoring. Counts include clarification and refusal. Slots only and SQL only count paired wins on the primary criterion. The last two columns use key-set agreement for executable cases.",
                 "lrrrrrrr","Suite & Questions & Slots exact & SQL exact & Slots only & SQL only & Slots secondary & SQL secondary",rows,r"\label{tab:pair}")


def build():
    replay=json.loads((ROOT/"revision/window/replay.json").read_text())
    if replay['source_sha256']!=sha256(ROOT/"revision/E3_kit/incoming_results/e3_qwen2_5_coder_7b.jsonl"):
        raise ValueError("Reply log changed")
    results=replay['records']
    if len(results)!=272 or len({(r['writer'],r['conversation'],r['method'],r['turn']) for r in results})!=272:
        raise ValueError("Reply coverage error")
    for method,expected in [('slot',(105,43,4,27,27)),('structured',(118,50,4,14,38))]:
        g=[r for r in results if r['method']==method]
        ran=[r for r in g if r['status']=='executed']
        if not all(r['full_fresh'] and r['direct_equal'] and r['logged_size_equal'] for r in ran):
            raise ValueError("Replay mismatch")
        got=(len(ran),sum(r['strategy']=='narrow_prior_residue' for r in ran),sum(r['status']=='unsupported_window' for r in g),sum(r['status']=='no_execution' for r in g),sum(not r['language_correct'] for r in ran))
        if got!=expected: raise ValueError((method,got))
    missing = [rel for rel in APPROVED if not (ROOT / rel).is_file()]
    if missing:
        raise SystemExit("missing approved files: " + ", ".join(missing))

    human = load_jsonl(ROOT / "revision/E1/human.jsonl")
    template = load_jsonl(ROOT / "revision/E1/template.jsonl")
    pilot = load_jsonl(ROOT / "revision/E1/pilot.jsonl")
    model = "qwen2.5-coder:7b"
    e1 = {
        ("human", 0, "slot"): e1_block(human, "human", model, 0, "slot"),
        ("human", 0, "structured"): e1_block(human, "human", model, 0, "structured"),
        ("human", 3, "slot"): e1_block(human, "human", model, 3, "slot"),
        ("human", 3, "structured"): e1_block(human, "human", model, 3, "structured"),
        ("generated", 3, "slot"): e1_block(template, "generated", model, 3, "slot"),
        ("generated", 3, "structured"): e1_block(template, "generated", model, 3, "structured"),
        ("pilot", 3, "slot"): e1_block(pilot, "pilot", model, 3, "slot"),
        ("pilot", 3, "structured"): e1_block(pilot, "pilot", model, 3, "structured"),
    }
    # The corrected file's published 7B counts. Fail if the jsonl drifts.
    expect = {
        ("human", 0, "slot"): (11, 0, 13, 16),
        ("human", 0, "structured"): (11, 0, 13, 16),
        ("human", 3, "slot"): (16, 0, 18, 18),
        ("human", 3, "structured"): (16, 0, 18, 18),
        ("generated", 3, "slot"): (101, 2, 108, 119),
        ("generated", 3, "structured"): (103, 2, 110, 120),
        ("pilot", 3, "slot"): (6, 0, 7, 6),
        ("pilot", 3, "structured"): (6, 0, 7, 6),
    }
    for key, (exact, clar, overall, result_set) in expect.items():
        got = e1[key]
        actual = (got["exact"], got["raw_clar"], got["overall"], got["result_set"])
        if actual != (exact, clar, overall, result_set):
            raise SystemExit(f"E1 {key} jsonl {actual} != RESULTS.md {expect[key]}")

    e2 = e2_means(load_jsonl(ROOT / "revision/window/e2.jsonl"))
    e4 = load_jsonl(ROOT / "revision/E4/e4.jsonl")
    by_fault = {r["fault"]: r for r in e4}
    wrong = by_fault["incorrect_mapping"]
    if abs(wrong["cls_f1"] - 0.013437430501094425) > 1e-12:
        raise SystemExit("E4 wrong-sign F1 changed")

    e8 = e8_rows()
    arms = ["full_batch", "conv_locked", "always_rerun", "mv_full_refresh", "proposed_record", "proposed"]
    turns = [
        "t1_initial", "t2_narrow_amount", "t3_narrow_dest", "t4_delay_bound",
        "t5_after_update", "t6_narrow_hours", "t7_tighter_bound",
    ]
    session = {}
    for arm in arms:
        walls, bytes_, rows = [], [], []
        for seed in (7, 8, 9):
            chosen = [r for r in e8[seed] if r["system"] == arm]
            if len(chosen) != 7:
                raise SystemExit(f"{arm} seed {seed} has {len(chosen)} turns")
            walls.append(sum(r["wall_s"] for r in chosen))
            bytes_.append(sum(r["bytes"] for r in chosen))
            rows.append(sum(r["rows_scanned"] for r in chosen))
        session[arm] = {
            "wall_mean": mean(walls),
            "wall_min": min(walls),
            "wall_max": max(walls),
            "bytes_mean": mean(bytes_),
            "rows_mean": mean(rows),
        }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tex = []
    tex.append("% Generated by tools/build_tables.py. Do not edit by hand.")
    qwen = qwen_blocks(
        human,
        template,
        load_jsonl(ROOT / "revision/E1/cap4096_json/human.jsonl"),
        load_jsonl(ROOT / "revision/E1/cap4096_json/template.jsonl"),
    )
    tex.append(e1_tex(e1))
    tex.append(e1_qwen_tex(qwen))
    tex.append(e2_tex(e2))
    tex.append(e4_tex(by_fault))
    tex.append(e6_tex())
    tex.append(e8_tex(e8, session, arms, turns))
    tex.append(ivm_tex())
    paired = paired_tex()
    tex.append(paired)
    (OUT_DIR / "revision_tables.tex").write_text(main_numbers("\n".join(tex)) + "\n")
    parts = {
        "e1_table.tex": e1_tex(e1),
        "e1_qwen_table.tex": e1_qwen_tex(qwen),
        "e2_table.tex": e2_tex(e2),
        "e4_table.tex": e4_tex(by_fault),
        "e6_table.tex": e6_tex(),
        "sql_table.tex": paired,
        "ivm_table.tex": ivm_tex(),
        "e8_tables.tex": e8_tex(e8, session, arms, turns),
    }
    for name, body in parts.items():
        (OUT_DIR / name).write_text("% Generated by tools/build_tables.py. Do not edit by hand.\n" + main_numbers(body.strip()) + "\n")

    lines = [
        "# Table sources",
        "",
        "Every sha256 is of the file bytes. Historical tables in the manuscript were audited against the `results/` JSONL and were not regenerated here. The revision tables are emitted by `tools/build_tables.py` into `generated/revision_tables.tex`.",
        "",
        "| File | sha256 | Used for |",
        "| --- | --- | --- |",
    ]
    for rel in dict.fromkeys(APPROVED):
        path = ROOT / rel
        note = HISTORICAL_NOTE.get(rel, "Revision table input.")
        lines.append(f"| `{rel}` | `{sha256(path)}` | {note} |")
    lines.append("")
    lines.append("Table 11 uses the 7B and 30B responses in revision/E3_kit/incoming_results/. Run tools/check_conversation_results.py --keys to regenerate conversation_check.json. See CONVERSATIONS.md for the paired check and tools/replay_conversations.py for both planner replays. Table 5 is scored from the `qwen3:30b-a3b` rows in `revision/E1/human.jsonl` and `revision/E1/template.jsonl` (cap 1,500, schema on structured output only) and from `revision/E1/cap4096_json/` (cap 4,096, schema on both front ends). The 7B rows in the same human and template files remain Table 4.")
    lines.append("")
    SOURCES_MD.write_text("\n".join(lines))
    print(f"wrote {OUT_DIR / 'revision_tables.tex'}")
    print(f"wrote {SOURCES_MD}")
    print("E8 proposed session wall", round(session["proposed"]["wall_mean"], 2),
          "mv", round(session["mv_full_refresh"]["wall_mean"], 2),
          "full", round(session["full_batch"]["wall_mean"], 2))
    print("Logical record-path accounting only, MB", round(session["proposed"]["bytes_mean"] / 1e6, 3),
          "mv", round(session["mv_full_refresh"]["bytes_mean"] / 1e6, 3))


def qwen_choose(rows, suite, shots, method, cap, force_json):
    chosen = []
    for row in rows:
        if row.get("model") != "qwen3:30b-a3b":
            continue
        if row.get("suite") != suite or row.get("shots") != shots or row.get("method") != method:
            continue
        manifest = row.get("manifest") or {}
        cap_seen = row.get("max_tokens")
        if cap_seen is None:
            cap_seen = manifest.get("max_tokens")
        if cap_seen != cap:
            continue
        if bool(row.get("force_json")) != force_json:
            continue
        chosen.append(row)
    return chosen


def qwen_score(rows, label):
    if not rows:
        raise SystemExit(f"no qwen3 rows for {label}")
    execute = [r for r in rows if r.get("gold_action") == "execute"]
    clarify = [r for r in rows if r.get("gold_action") == "clarify"]
    exact = sum(1 for r in execute if r.get("exact_spec") is True)
    raw_clar = sum(1 for r in clarify if r.get("raw_action") == "clarify")
    overall = sum(1 for r in rows if r.get("overall_correct") is True)
    unparseable = sum(1 for r in rows if r.get("raw_action") == "unparseable")
    false_credit = sum(
        1 for r in clarify
        if r.get("overall_correct") is True and r.get("raw_action") != "clarify"
    )
    if false_credit:
        raise SystemExit(f"{label} credits {false_credit} non-clarify replies as clarifications")
    ids = sorted(r.get("id") for r in rows if r.get("raw_action") == "unparseable")
    return {
        "n": len(rows),
        "n_exec": len(execute),
        "n_clar": len(clarify),
        "exact": exact,
        "raw_clar": raw_clar,
        "overall": overall,
        "unparseable": unparseable,
        "unparseable_ids": ids,
    }


def qwen_blocks(human_1500, template_1500, human_4096, template_4096):
    pairs = defaultdict(dict)
    for row in human_4096 + template_4096:
        key = (row["suite"],row["shots"],row["id"])
        if row["method"] in pairs[key]:
            raise ValueError("Duplicate request")
        pairs[key][row["method"]] = row
    raw_equal = correct_equal = 0
    for pair in pairs.values():
        a, b = pair["slot"], pair["structured"]
        if any(a[k]!=b[k] for k in ("model","prompt_sha256","text","example_ids","history","schema_version","max_tokens","force_json","gold")):
            raise ValueError("Repeat conditions differ")
        raw_equal += a["raw"] == b["raw"]
        correct_equal += a["overall_correct"] == b["overall_correct"]
    if (len(pairs),raw_equal,correct_equal) != (260,224,259):
        raise ValueError((len(pairs),raw_equal,correct_equal))
    specs = [
        ("cap1500", human_1500, "human", 0, "slot", 1500, False, (4, 0, 4, 51, 60)),
        ("cap1500", human_1500, "human", 0, "structured", 1500, False, (17, 13, 32, 0, 60)),
        ("cap1500", human_1500, "human", 3, "slot", 1500, False, (10, 0, 10, 44, 60)),
        ("cap1500", human_1500, "human", 3, "structured", 1500, False, (16, 17, 36, 0, 60)),
        ("cap1500", template_1500, "generated", 3, "slot", 1500, False, (54, 1, 56, 83, 140)),
        ("cap1500", template_1500, "generated", 3, "structured", 1500, False, (117, 8, 130, 0, 140)),
        ("cap4096", human_4096, "human", 0, "slot", 4096, True, (17, 13, 32, 0, 60)),
        ("cap4096", human_4096, "human", 0, "structured", 4096, True, (17, 13, 32, 0, 60)),
        ("cap4096", human_4096, "human", 3, "slot", 4096, True, (16, 16, 35, 1, 60)),
        ("cap4096", human_4096, "human", 3, "structured", 4096, True, (16, 17, 36, 0, 60)),
        ("cap4096", template_4096, "generated", 3, "slot", 4096, True, (117, 8, 130, 0, 140)),
        ("cap4096", template_4096, "generated", 3, "structured", 4096, True, (117, 8, 130, 0, 140)),
    ]
    out = {}
    for arm, rows, suite, shots, method, cap, force_json, expect in specs:
        label = f"{arm} {suite} shots={shots} {method}"
        chosen = qwen_choose(rows, suite, shots, method, cap, force_json)
        scored = qwen_score(chosen, label)
        actual = (scored["exact"], scored["raw_clar"], scored["overall"], scored["unparseable"], scored["n"])
        if actual != expect:
            raise SystemExit(f"{label} jsonl {actual} != fairness doc {expect}")
        out[(arm, suite, shots, method)] = scored
    lone = out[("cap4096", "human", 3, "slot")]["unparseable_ids"]
    if lone != ["h15"]:
        raise SystemExit(f"cap 4096 three-example slot unparseable ids are {lone}, expected h15")
    return out


def e1_qwen_tex(qwen):
    labels = {
        "cap1500": "1,500; schema on structured only",
        "cap4096": "4,096; fixed schema",
    }
    methods = {"slot": "Slot filling", "structured": "Structured output"}
    order = [
        ("cap1500", "human", 0, "Author-written", 26, 29, 60),
        ("cap1500", "human", 3, "Author-written", 26, 29, 60),
        ("cap1500", "generated", 3, "Template", 120, 15, 140),
        ("cap4096", "human", 0, "Author-written", 26, 29, 60),
        ("cap4096", "human", 3, "Author-written", 26, 29, 60),
        ("cap4096", "generated", 3, "Template", 120, 15, 140),
    ]
    rows = []
    for arm, suite, shots, suite_label, exec_den, clar_den, n in order:
        for method in ("slot", "structured"):
            block = qwen[(arm, suite, shots, method)]
            rows.append(
                f"{labels[arm]} & {suite_label} & {shots} & {methods[method] if arm=='cap1500' else ('Repeat A' if method=='slot' else 'Repeat B')} & "
                f"{block['exact']}/{exec_den} & {block['raw_clar']}/{clar_den} & "
                f"{block['overall']}/{n} & {block['unparseable']}/{n} \\\\"
            )
    body = "\n".join(rows)
    return rf"""
\begin{{table*}}[!t]
\setcounter{{table}}{{18}}
\renewcommand{{\thetable}}{{\arabic{{table}}}}
\caption{{Output constraints and repeatability for \texttt{{qwen3:30b-a3b}} with thinking disabled and temperature zero. Snapshot seed 7, model seed 0. At 1,500 tokens only structured output used the schema. At 4,096 tokens A and B are repeated calls with identical settings and distinct cache labels (slot and structured, respectively). An unparseable reply to h15 in repeat A receives no clarification credit.}}
\centering\footnotesize
\resizebox{{\textwidth}}{{!}}{{%
\begin{{tabular}}{{llllrrrr}}
\toprule
Decoding & Suite & Shots & Method & Exact specification & Raw clarification & Overall & Unparseable \\
\midrule
{body}
\bottomrule
\end{{tabular}}%
}}
\end{{table*}}
"""


def e1_row(label, shots, method, block, exec_den, clar_den, n):
    return (
        f"{label} & {shots} & {method} & {block['exact']}/{exec_den} & "
        f"{block['raw_clar']}/{clar_den} & {block['overall']}/{n} & {block['result_set']}/{exec_den} \\\\"
    )


def e1_tex(e1):
    rows = [
        e1_row("Author-written", 0, "Slot filling", e1[("human", 0, "slot")], 26, 29, 60),
        e1_row("Author-written", 0, "Structured output", e1[("human", 0, "structured")], 26, 29, 60),
        e1_row("Author-written", 3, "Slot filling", e1[("human", 3, "slot")], 26, 29, 60),
        e1_row("Author-written", 3, "Structured output", e1[("human", 3, "structured")], 26, 29, 60),
        e1_row("Template", 3, "Slot filling", e1[("generated", 3, "slot")], 120, 15, 140),
        e1_row("Template", 3, "Structured output", e1[("generated", 3, "structured")], 120, 15, 140),
    ]
    body = "\n".join(rows)
    return rf"""
\begin{{table*}}[!t]
\setcounter{{table}}{{17}}
\renewcommand{{\thetable}}{{\arabic{{table}}}}
\caption{{Structured output versus slot filling for \texttt{{qwen2.5-coder:7b}}, temperature 0, score version 2. Snapshot seed 7, model seed 0. Exact specification is the primary execution count. Raw clarification is the model's own action, before the catalog rewrite. Result-set match is secondary: on this seed a wrong cent threshold can still return the gold identifiers. Source: \texttt{{revision/E1/human.jsonl}} and \texttt{{revision/E1/template.jsonl}}.}}
\centering\footnotesize
\resizebox{{\textwidth}}{{!}}{{%
\begin{{tabular}}{{lllllll}}
\toprule
Suite & Shots & Method & Exact specification & Raw clarification & Overall & Result-set match \\
\midrule
{body}
\bottomrule
\end{{tabular}}%
}}
\end{{table*}}
"""


def e2_line(scale, arm_label, turn, stats):
    return (
        f"{scale} & {arm_label} & {turn} & {fmt_int(stats['rows'])} & {fmt_int(stats['index'])} & {fmt_mb(stats['mb'])} & "
        f"{fmt_mb(stats['probe_mb'])} & {fmt_s(stats['wall'])} & {fmt_s(stats['guard'])} \\\\"
    )


def e2_tex(e2):
    wanted = [
        (10_000_000, "10M", "mv_full_refresh", "View", "t1 initial"),
        (10_000_000, "10M", "proposed", "Proposed", "t1 initial"),
        (10_000_000, "10M", "mv_full_refresh", "View", "t4 delay bound"),
        (10_000_000, "10M", "proposed", "Proposed", "t4 delay bound"),
        (10_000_000, "10M", "mv_full_refresh", "View", "t5 after update"),
        (10_000_000, "10M", "proposed", "Proposed", "t5 after update"),
        (10_000_000, "10M", "mv_full_refresh", "View", "t7 tighter bound"),
        (10_000_000, "10M", "proposed", "Proposed", "t7 tighter bound"),
        (1_000_000, "1M", "mv_full_refresh", "View", "t1 initial"),
        (1_000_000, "1M", "proposed", "Proposed", "t1 initial"),
        (1_000_000, "1M", "mv_full_refresh", "View", "t5 after update"),
        (1_000_000, "1M", "proposed", "Proposed", "t5 after update"),
    ]
    turn_key = {
        "t1 initial": "t1_initial",
        "t4 delay bound": "t4_delay_bound",
        "t5 after update": "t5_after_update",
        "t7 tighter bound": "t7_tighter_bound",
    }
    rows = []
    for n, scale, arm, label, turn_name in wanted:
        stats = e2[(n, arm, turn_key[turn_name])]
        rows.append(e2_line(scale, label, turn_name, stats))
    body = "\n".join(rows)
    return rf"""
\begin{{table*}}[!t]
\setcounter{{table}}{{19}}
\renewcommand{{\thetable}}{{\arabic{{table}}}}
\caption{{Local full refresh and proposed comparison after the window repair, seeds 7, 11 and 19. Means over three runs. Logical MB include probes and exclude index construction. Wall time includes the guard and index. On every turn all three arms agree with fresh execution and class F1 is 1.000. Both displayed arms scan zero rows on filtering turns. Those turns are omitted.}}
\centering\footnotesize
\resizebox{{\textwidth}}{{!}}{{%
\begin{{tabular}}{{lllrrrrrr}}
\toprule
Scale & Arm & Turn & Scan rows & Index rows & MB & Probe MB & Wall (s) & Guard (s) \\
\midrule
{body}
\bottomrule
\end{{tabular}}%
}}
\end{{table*}}
"""


def e4_tex(by_fault):
    wrong = by_fault["incorrect_mapping"]
    f1 = f"{wrong['cls_f1']:.6f}"
    prec = f"{wrong['cls_precision']:.5f}"
    rec = f"{wrong['cls_recall']:.3f}"
    only_bad = f"{wrong['n_only_faulty']:,}"
    only_good = f"{wrong['n_only_correct']:,}"
    return rf"""
\begin{{table*}}[!t]
\setcounter{{table}}{{20}}
\renewcommand{{\thetable}}{{\arabic{{table}}}}
\caption{{Catalog faults, 100,000 rows, seed 7, snapshot time 168. The wrong-sign class F1 is {f1}. Source: \texttt{{revision/E4/e4.jsonl}}.}}
\centering\footnotesize
\begin{{tabular}}{{llll}}
\toprule
Fault & Gate & Engine & Detectable \\
\midrule
Missing sign field & flags the problem & not run & yes \\
Stale name \texttt{{gl\_postings}} & asks which live store & not run & yes \\
Ambiguous mapping & asks which mapping & not run & yes \\
Plausible wrong sign & executes & ran & no \\
\bottomrule
\end{{tabular}}
\end{{table*}}
"""


def e6_tex():
    d=ROOT/"revision/window"
    for f,counts in [("ref48.json",(25,23)),("ref300.json",(168,132))]:
        r=json.loads((d/f).read_text())
        if (r["safe_pairs"],r["unsafe_pairs"])!=counts or r["unsafe_accepted"] or r["safe_mismatch"]: raise ValueError(f)
    if "61 passed," not in (d/"checked.log").read_text(): raise ValueError("Checked suite count")
    if "44 passed," not in (d/"suite.log").read_text(): raise ValueError("Test count")
    drift=load_jsonl(d/"drift.jsonl")
    if len(drift)!=1100 or len({tuple(a[k] for k in ("workload","seed","drift_rate","session","system","turn","guard")) for a in drift})!=1100 or sum(r["guard"]=="on" and r["cls_f1"]==1 for r in drift)!=550: raise ValueError("Drift coverage")
    spark=load_jsonl(d/"spark1m.jsonl")
    if len(spark)!=42 or len({(r["turn"],r["system"]) for r in spark})!=42 or not all(r["agree_fresh"] and r["cls_f1"]==1 for r in spark): raise ValueError("Local Spark")
    return r"""
\begin{table*}[!t]
\setcounter{table}{21}
\renewcommand{\thetable}{\arabic{table}}
\caption{Local checks include the window, amount, delay-context and orphan regressions. The refinement generator and pair seeds were 17 and 42, respectively. The 1M Spark check predates the additional local tests. The test suite includes separate emulator and Spark checks of an update beyond the cached hours and a duplicate outside the visible window.}
\centering\footnotesize
\begin{tabular}{ll}
\toprule
Check & Result \\
\midrule
Local test suite & 61 passed, including five Spark tests \\
Residue comparison in the refinement test & destination, transaction, class, partition, cents, merchant, service \\
48 pairs & 25 refining, 0 mismatches, 23 non-refining, 0 accepted \\
300 pairs & 168 refining, 0 mismatches, 132 non-refining, 0 accepted \\
Single-host Spark, 1M, seed 7 & 42 of 42 arm-turns agreed with fresh execution \\
Correlation-key rewrite, no version bump & still outside the proposition \\
\bottomrule
\end{tabular}
\end{table*}
"""


def table(number, caption, fmt, header, rows, label=""):
    return "\n".join([r"\begin{table*}[!t]", r"\setcounter{table}{%d}"%(number-1),
        r"\renewcommand{\thetable}{\arabic{table}}",r"\caption{"+caption+"}",label,
        r"\centering\footnotesize",r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{"+fmt+"}",r"\toprule", header+r" \\", r"\midrule",
        *(row+r" \\" for row in rows),r"\bottomrule",r"\end{tabular}%","}",r"\end{table*}"])


def e8_tex(e8, session, arms, turns):
    names = ["Full batch","Locked record","Always rerun","Materialized view","Record plus reuse","Adaptive"]
    rows = []
    for seed, values in e8.items():
        if {(r["system"],r["turn"]) for r in values} != {(a,t) for a in arms for t in turns}:
            raise ValueError(f"Missing or duplicate arm-turn for {seed}")
        if any(r["seed"]!=seed or any(r[c]<0 for c in ("input_bytes","input_records","shuffle_read_bytes","wall_s")) for r in values):
            raise ValueError("Seed or metric error")
    for arm, label in zip(arms,names):
        def total(c):
            return mean(sum(r[c] for r in rs if r["system"]==arm) for rs in e8.values())
        s=session[arm]
        rows.append(f"{label} & {s['wall_mean']:.2f} [{s['wall_min']:.2f}, {s['wall_max']:.2f}] & "
                    f"{total('input_bytes')/1e6:.1f} & {total('input_records'):,.0f} & {total('shuffle_read_bytes')/1e6:.1f}")
    result = table(23,"Four-worker Spark comparison with the corrected window and digest logic. Seven-turn totals averaged over seeds 7, 8 and 9, with the minimum and maximum wall times. Each seed has 42 arm-turns with fresh agreement and planted F1 of 1.000. Spark shuffle includes local reads. Input and shuffle are separate stage metrics, in decimal MB.","lrrrr","Arm & Wall (s), mean [min, max] & Input MB & Input records & Shuffle-read MB",rows)
    detail=[]
    for i, label in [(0,"Initial"),(3,"Widened bound"),(4,"Snapshot change"),(6,"Tightened bound")]:
        def value(arm,field):
            return mean(r[field] for rs in e8.values() for r in rs if r["system"]==arm and r["turn"]==turns[i])
        wall=[f"{value(arm,'wall_s'):.2f}" for arm in ["proposed","mv_full_refresh","proposed_record","full_batch"]]
        reads=[f"{value(arm,'input_bytes')/1e6:.1f}" for arm in ["proposed","mv_full_refresh"]]
        detail.append(" & ".join([label]+wall+reads))
    return result+"\n"+table(24,"Nonfilter turns of Table 9, seeds 7, 8 and 9. The view uses full refresh. The two bound changes use record comparison with partition reuse in both guarded arms.","lrrrrrr","Turn & Adaptive (s) & View (s) & Record + reuse (s) & Full scan (s) & Adaptive input MB & View input MB",detail)


def ivm_tex():
    raw=load_jsonl(ROOT/"revision/window/ivm_local.jsonl")
    groups=defaultdict(list)
    for r in raw:
        if r["record_type"]=="turn":
            groups[r["turn"],r["arm"]].append(r)
            if not r["agree_fresh"] or r["cls_f1"]!=1:
                raise ValueError("Incorrect IVM session result")
    if len(groups)!=28 or any(sorted(r["seed"] for r in v)!=[7,11,19] for v in groups.values()):
        raise ValueError("Incomplete IVM data")
    arms={"ivm_partition":"Incremental view","mv_full_refresh":"Full refresh","record_reuse":"Record + reuse","proposed":"Proposed"}
    rows=[]
    for t,label in [(1,"Initial"),(4,"Widened bound"),(5,"Snapshot change"),(7,"Tightened bound")]:
        for arm,name in arms.items():
            g=next(v for (turn,k),v in groups.items() if turn.startswith(f"t{t}_") and k==arm)
            def avg(key):
                return mean(r[key] for r in g)
            rows.append(f"{label} & {name} & {avg('rows_examined'):,.0f} & {avg('index_rows'):,.0f} & {avg('scan_bytes')/1e6:.3f} & 3/3")
    for arm,name in arms.items():
        q=[r for r in raw if r["record_type"]=="cross_partition" and r["arm"]==arm]
        if len(q)!=2: raise ValueError("Missing drift fixture")
        rows.append(f"Drift fixture & {name} & -- & -- & -- & {sum(r['agree_fresh'] for r in q)}/2")
    return table(26,"Local comparison on 1M rows, two destinations, seeds 7, 11 and 19. Scan rows and logical MB exclude the shared driver index. Index rows count entries newly indexed by each arm. Record plus reuse builds the shared index first. A zero for Proposed means it reused that index. Agreement uses fresh execution for the session and a global key join for the two fixture phases.","llrrrr","Scenario & Arm & Scan rows & Index rows & Logical MB & Agree",rows,r"\label{tab:ivm}")


if __name__ == "__main__":
    build()
