"""Ingest outside-writer conversations. Refuses undersized or synthetic studies.

A real run requires at least 3 writers, 30 conversations, and 10 conversations
labelled by two writers. Synthetic files are not study data. `--dry-run` on a
synthetic bundle that meets the counts writes SYNTHETIC_DRYRUN_NOT_RESULTS and
does not call a model.

    .venv/bin/python revision/E3_kit/ingest_study.py --dir revision/E3_kit/incoming
    .venv/bin/python revision/E3_kit/ingest_study.py --dir revision/E3_kit/synthetic_dryrun --dry-run
"""
import argparse
import json
import os
import sys
from collections import defaultdict

KIT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(KIT))
sys.path.insert(0, ROOT)

from revision.E3_kit.validate_labels import load_questions, validate  # noqa: E402

MIN_WRITERS = 3
MIN_CONVERSATIONS = 30
MIN_DOUBLE = 10
MARKER = "SYNTHETIC_DRYRUN_NOT_RESULTS"


def load_dir(directory):
    """Load every label file. Duplicate ids inside one file are errors. The same id in two files is a double label."""
    paths = sorted(
        os.path.join(directory, name)
        for name in os.listdir(directory)
        if name.endswith(".jsonl") or name.endswith(".csv")
    )
    if not paths:
        raise SystemExit(f"No JSONL or CSV files in {directory}")
    conversations = []
    errors, warnings = [], []
    for path in paths:
        file_rows = load_questions(path)
        file_errors, file_warnings = validate(file_rows, allow_synthetic=True)
        errors.extend(f"{os.path.basename(path)}: {err}" for err in file_errors)
        warnings.extend(file_warnings)
        for conv in file_rows:
            conv = dict(conv)
            conv["_source"] = os.path.basename(path)
            conversations.append(conv)
    return conversations, errors, warnings


def texts_of(conv):
    return tuple((turn.get("text") or "").strip() for turn in conv.get("turns") or [])


def study_counts(conversations):
    errors = []
    by_id = defaultdict(list)
    for conv in conversations:
        writer = str(conv.get("writer_id") or "").strip()
        cid = str(conv.get("conversation_id") or "").strip()
        if not writer or not cid:
            errors.append(f"{conv.get('_source')}: missing writer_id or conversation_id")
            continue
        by_id[cid].append(conv)
    writers = {str(c.get("writer_id")).strip() for c in conversations if str(c.get("writer_id") or "").strip()}
    double = []
    for cid, group in sorted(by_id.items()):
        ids = {str(c.get("writer_id")).strip() for c in group}
        if len(ids) < 2:
            continue
        texts = {texts_of(c) for c in group}
        if len(texts) != 1:
            errors.append(f"{cid}: double label texts do not match; not counted")
            continue
        double.append(cid)
    synthetic = any(c.get("synthetic") is True or c.get("not_for_paper") is True for c in conversations)
    return dict(
        writers=len(writers),
        writer_ids=sorted(writers),
        conversations=len(by_id),
        double_labelled=len(double),
        double_ids=double,
        synthetic=synthetic,
        errors=errors,
    )


def gate(counts):
    reasons = list(counts["errors"])
    if counts["writers"] < MIN_WRITERS:
        reasons.append(f"refusing: {counts['writers']} writers, need at least {MIN_WRITERS}")
    if counts["conversations"] < MIN_CONVERSATIONS:
        reasons.append(f"refusing: {counts['conversations']} conversations, need at least {MIN_CONVERSATIONS}")
    if counts["double_labelled"] < MIN_DOUBLE:
        reasons.append(
            f"refusing: {counts['double_labelled']} double-labelled conversations, need at least {MIN_DOUBLE}"
        )
    return reasons


def write_dry_marker(directory, counts, destination):
    payload = dict(
        label=MARKER,
        not_results=True,
        model_called=False,
        directory=directory,
        writers=counts["writers"],
        writer_ids=counts["writer_ids"],
        conversations=counts["conversations"],
        double_labelled=counts["double_labelled"],
        note="Synthetic dry run of the ingestion gate. Not study results and not for the paper.",
    )
    json_path = os.path.join(destination, f"{MARKER}.json")
    md_path = os.path.join(destination, f"{MARKER}.md")
    with open(json_path, "w") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    with open(md_path, "w") as handle:
        handle.write(
            f"# {MARKER}\n\n"
            "This is a synthetic dry run of the ingestion gate. No model was called. "
            "These are not study results and they are not for the paper.\n\n"
            f"- Writers: {counts['writers']} ({', '.join(counts['writer_ids'])})\n"
            f"- Conversations: {counts['conversations']}\n"
            f"- Double-labelled conversations: {counts['double_labelled']}\n"
        )
    return json_path, md_path


def main():
    ap = argparse.ArgumentParser(description="Ingest a writer directory or refuse it")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--dry-run", action="store_true", help="do not call a model; synthetic bundles write the marker file")
    ap.add_argument("--allow-synthetic", action="store_true")
    a = ap.parse_args()
    conversations, label_errors, warnings = load_dir(a.dir)
    for warning in warnings:
        print(f"warning: {warning}")
    if label_errors:
        sys.exit("Refusing: labels are not valid catalog labels:\n- " + "\n- ".join(label_errors))
    counts = study_counts(conversations)
    reasons = gate(counts)
    print(
        f"writers={counts['writers']} conversations={counts['conversations']} "
        f"double_labelled={counts['double_labelled']} synthetic={counts['synthetic']}"
    )
    if reasons:
        sys.exit("Refusing to run.\n- " + "\n- ".join(reasons))
    if counts["synthetic"] and not a.dry_run:
        sys.exit(
            "Refusing to run a model on synthetic conversations. "
            f"Use --dry-run to write {MARKER} only."
        )
    if a.dry_run:
        if not counts["synthetic"]:
            sys.exit("Refusing dry-run: this directory is not marked synthetic, so a dry run would look like a study.")
        paths = write_dry_marker(a.dir, counts, KIT)
        print(f"{MARKER}: wrote {paths[0]} and {paths[1]}. No model was called.")
        return
    # Real study. Import the harness only after the gate has passed.
    from revision.E3_kit.run_e3 import LocalCache, run_conversations, write_report
    import run_e1 as E

    model = os.environ.get("LLM_MODEL", "qwen2.5-coder:7b")
    shots = int(os.environ.get("E3_SHOTS", "3"))
    tag = "".join(ch if ch.isalnum() else "_" for ch in model).strip("_")
    out = os.path.join(KIT, "incoming_results", f"e3_{tag}.jsonl")
    report = os.path.join(KIT, "incoming_results", f"e3_{tag}.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cache = LocalCache(os.path.join(KIT, "incoming_results", f"cache_{tag}.jsonl"))
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    key = os.environ.get("LLM_API_KEY", "ollama")
    import time
    t0 = time.time()
    _W, snap = E.H.build_world()
    pool = E.pool_for("human", E.build_human_suite(), []) if shots else []
    # One copy of each conversation for the run: the frozen file is the first copy.
    frozen = []
    seen = set()
    for conv in conversations:
        cid = conv["conversation_id"]
        if cid in seen:
            continue
        seen.add(cid)
        frozen.append(conv)
    rows = run_conversations(frozen, snap, pool, model, base, key, shots, cache)
    with open(out, "w") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    write_report(report, rows, a.dir, time.time() - t0)
    print(f"wrote {report}")


if __name__ == "__main__":
    main()
