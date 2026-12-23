"""End-to-end conversation harness for the outside-writer study.

Each conversation is played separately through slot filling and through structured
output. A method's own previous reply is the next turn's history. The gold label
is used only for scoring. When the catalog gate accepts a specification, the
same executor used by E1 runs it.

Raw clarification is the model action `clarify`. A catalog rewrite of `execute`
into `clarify` is validator-blocked and is counted separately. A wrong execution
is a specification that actually ran and is not the gold specification.
A conversation succeeds for a method only when every turn succeeds for that method.

    cd .
    export PYTHONPATH=.
    .venv/bin/python revision/E3_kit/run_e3.py --questions revision/E3_kit/smoke_conversations.jsonl --allow-synthetic --shots 0 --model qwen2.5-coder:7b
"""
import argparse
import hashlib
import json
import os
import sys
import time

KIT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(KIT))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import run_e1 as E  # noqa: E402
from nl.structured import chat  # noqa: E402
from revision.E3_kit.validate_labels import load_questions, validate  # noqa: E402

METHODS = ("slot", "structured")


class LocalCache:
    def __init__(self, path):
        self.path = path
        self.d = {}
        if os.path.exists(path):
            for line in open(path):
                if line.strip():
                    rec = json.loads(line)
                    self.d[rec["k"]] = rec
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.handle = open(path, "a")

    def get(self, key):
        return self.d.get(key)

    def put(self, key, value, secs, attempts):
        rec = {"k": key, "v": value, "secs": secs, "http_attempts": attempts}
        self.d[key] = rec
        self.handle.write(json.dumps(rec) + "\n")
        self.handle.flush()


def _gold_set(snap, gold):
    if gold.get("action") != "execute":
        return None
    return E.H.execute_spec(snap, E.H.gold_spec(gold))


def run_conversations(conversations, snap, pool, model, base, key, shots, cache):
    rows = []
    disable_think = str(model).startswith("qwen3")
    for conv in conversations:
        histories = {method: [] for method in METHODS}
        for index, turn in enumerate(conv["turns"], start=1):
            gold = turn["gold"]
            gold_set = _gold_set(snap, gold)
            for method in METHODS:
                system, _examples = E.system_and_examples(turn["text"], pool, shots)
                payload_key = json.dumps(dict(
                    model=model, method=method, shots=shots, system=system,
                    history=histories[method], user=turn["text"], think=False if disable_think else None,
                ), sort_keys=True)
                cache_key = hashlib.sha256(payload_key.encode()).hexdigest()
                hit = cache.get(cache_key)
                t0 = time.time()
                if hit:
                    raw, secs, attempts, cached = hit["v"], hit["secs"], hit["http_attempts"], True
                else:
                    raw, attempts = chat(
                        system, turn["text"], model, base, key,
                        history=histories[method], schema=(method == "structured"),
                        think=False if disable_think else None,
                    )
                    secs = time.time() - t0
                    cache.put(cache_key, raw, secs, attempts)
                    cached = False
                scored = E.score_raw(raw, gold, gold_set, snap)
                histories[method].append({"user": turn["text"], "assistant": raw})
                rows.append(dict(
                    conversation_id=conv["conversation_id"],
                    writer_id=conv.get("writer_id"),
                    synthetic=bool(conv.get("synthetic")),
                    turn=index,
                    n_turns=len(conv["turns"]),
                    method=method,
                    model=model,
                    shots=shots,
                    text=turn["text"],
                    gold_action=gold.get("action"),
                    raw_action=scored["raw_action"],
                    validator_action=scored["validator_action"],
                    validator_blocked=scored["validator_blocked"],
                    raw_clarification=scored["raw_action"] == "clarify",
                    raw_refusal=scored["raw_action"] == "refuse",
                    wrong_execution=scored["wrong_execution"],
                    exact_spec=scored["exact_spec"],
                    result_set_match=scored["result_set_match"],
                    overall_correct=scored["overall_correct"],
                    got_size=scored["got_size"],
                    secs=secs,
                    cached=cached,
                    raw=raw,
                ))
                print(
                    f"{model} {conv['conversation_id']} t{index} {method:10s} "
                    f"gold={gold.get('action')} raw={scored['raw_action']} "
                    f"blocked={int(scored['validator_blocked'])} wrong={int(scored['wrong_execution'])} "
                    f"ok={int(scored['overall_correct'])} {secs:.1f}s",
                    flush=True,
                )
    return rows


def _conversation_rows(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault((row["conversation_id"], row["method"]), []).append(row)
    summary = []
    for (cid, method), turns in grouped.items():
        turns = sorted(turns, key=lambda r: r["turn"])
        summary.append(dict(
            conversation_id=cid, method=method, model=turns[0]["model"], turns=len(turns),
            success=all(t["overall_correct"] for t in turns),
            wrong_executions=sum(bool(t["wrong_execution"]) for t in turns),
            raw_clarifications=sum(bool(t["raw_clarification"]) for t in turns),
            validator_blocked=sum(bool(t["validator_blocked"]) for t in turns),
            refusals=sum(bool(t["raw_refusal"]) for t in turns),
        ))
    return summary


def write_report(path, rows, questions_path, wall_s):
    lines = ["# E3 conversation run", ""]
    if rows and rows[0].get("synthetic"):
        lines.append("These conversations are synthetic. They prove the harness. They are not study data and they are not for the paper.")
        lines.append("")
    lines.append(f"Questions: `{questions_path}`.")
    lines.append("History on later turns is that method's own previous reply, not the gold label.")
    lines.append("A turn succeeds when the raw action matches a clarify or refuse label, or the executed specification matches an execute label exactly.")
    lines.append("Validator-blocked means the model said execute and the catalog gate refused to run it. That is not a clarification.")
    lines.append(f"Wall clock: {wall_s:.1f}s.")
    lines.append("")
    lines.append("## Per turn")
    lines.append("")
    lines.append("| conversation | turn | method | gold | raw action | raw clarification | validator-blocked | refusal | wrong execution | turn success |")
    lines.append("|---|---:|---|---|---|---:|---:|---:|---:|---:|")
    for row in rows:
        lines.append(
            f"| {row['conversation_id']} | {row['turn']} | {row['method']} | {row['gold_action']} | "
            f"{row['raw_action']} | {int(row['raw_clarification'])} | {int(row['validator_blocked'])} | "
            f"{int(row['raw_refusal'])} | {int(row['wrong_execution'])} | {int(row['overall_correct'])} |"
        )
    lines.append("")
    lines.append("## Per conversation")
    lines.append("")
    lines.append("Whole-conversation success means every turn succeeded for that method.")
    lines.append("")
    lines.append("| conversation | method | turns | success | wrong executions | raw clarifications | validator-blocked | refusals |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    summaries = _conversation_rows(rows)
    for item in summaries:
        lines.append(
            f"| {item['conversation_id']} | {item['method']} | {item['turns']} | {int(item['success'])} | "
            f"{item['wrong_executions']} | {item['raw_clarifications']} | {item['validator_blocked']} | {item['refusals']} |"
        )
    lines.append("")
    by_method = {}
    for item in summaries:
        by_method.setdefault(item["method"], []).append(item)
    for method, items in by_method.items():
        ok = sum(i["success"] for i in items)
        lines.append(f"**{method}** whole-conversation success: {ok}/{len(items)}.")
    lines.append("")
    open(path, "w").write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description="Run labelled conversations through both E1 methods")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen2.5-coder:7b"))
    ap.add_argument("--shots", type=int, default=3)
    ap.add_argument("--allow-synthetic", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--report", default=None)
    a = ap.parse_args()
    conversations = load_questions(a.questions)
    errors, warnings = validate(conversations, allow_synthetic=a.allow_synthetic)
    for warning in warnings:
        print(f"warning: {warning}", flush=True)
    if errors:
        sys.exit("Refusing to call a model. Labels are not valid:\n- " + "\n- ".join(errors))
    tag = "".join(ch if ch.isalnum() else "_" for ch in a.model).strip("_")
    out = a.out or os.path.join(KIT, f"e3_{tag}.jsonl")
    report = a.report or os.path.join(KIT, f"e3_{tag}.md")
    cache = LocalCache(os.path.join(KIT, f"cache_{tag}.jsonl"))
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    key = os.environ.get("LLM_API_KEY", "ollama")
    print(f"building world for {len(conversations)} conversations", flush=True)
    t_wall = time.time()
    _W, snap = E.H.build_world()
    human = E.build_human_suite()
    pool = E.pool_for("human", human, []) if a.shots else []
    rows = run_conversations(conversations, snap, pool, a.model, base, key, a.shots, cache)
    with open(out, "w") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    write_report(report, rows, a.questions, time.time() - t_wall)
    print(f"wrote {report}", flush=True)


if __name__ == "__main__":
    main()
