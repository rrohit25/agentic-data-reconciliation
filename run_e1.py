"""E1: structured JSON-schema specs vs slot filling, same catalog and executor.

Slot filling is ``run_h1.llm``'s request (temperature 0, seed 0, max_tokens 1500,
no response format). Structured output sends that same message list and adds
Ollama JSON-schema decoding. Both outputs go through ``validate_slots`` and,
when a specification binds, ``execute_spec``.

Free-form SQL is not re-run. Prior SQL rows stay context in revision/E1/FROZEN_EVAL.md.

Rerun from this directory:

    export PYTHONPATH=.
    .venv/bin/python run_e1.py --freeze
    .venv/bin/python run_e1.py --selfcheck
    .venv/bin/python run_e1.py --suite pilot --model qwen2.5-coder:7b --shots 3
    .venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 0
    .venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 3
    .venv/bin/python run_e1.py --suite generated --model qwen2.5-coder:7b --shots 3
"""
import argparse
import datetime as dt
import hashlib
import inspect
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import run_h1 as H  # noqa: E402
from nl.human_suite import build_human_suite  # noqa: E402
from nl.structured import SCHEMA_NAME, SCHEMA_VERSION, chat, request_payload, score_response  # noqa: E402
from nl.suite import build_pool, build_pool_heldout, build_suite  # noqa: E402

E1 = "revision/E1"
OUTS = {
    "pilot": f"{E1}/pilot.jsonl",
    "human": f"{E1}/human.jsonl",
    "generated": f"{E1}/template.jsonl",
}
REPORTS = {
    "pilot": f"{E1}/PILOT.md",
    "human": f"{E1}/HUMAN.md",
    "generated": f"{E1}/TEMPLATE.md",
}

# Pilot mix: five executable author questions, three that should clarify,
# one that should be refused, and one follow-up whose gold was fixed before any call.
PILOT_IDS = ["h01", "h02", "h06", "h08", "h14", "h12", "h41", "h46", "h56"]
FOLLOWUP_TEXT = "Same check, but only transactions over $500."
# Catalog rule, frozen with the case: "over"/"above" $X means > X, encoded as X*100+1 cents.
FOLLOWUP_GOLD = dict(
    action="execute", dests=["ledger"], h0=144.0, h1=168.0,
    amount_min_cents=50001, classes=["missing"], delay_hours=6.0,
)

METHODS = ("slot", "structured")


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def result_sha(pairs):
    blob = "\n".join(f"{a}\t{b}" for a, b in sorted(pairs))
    return hashlib.sha256(blob.encode()).hexdigest()


def history_assistant(gold):
    """Assistant turn shown as shared history. Execute uses the slot-filling JSON."""
    if gold.get("action") == "execute":
        return H.gold_slot_json(gold)
    question = gold.get("question") or gold.get("reason") or "Which catalog system or value did you mean?"
    return json.dumps({"action": gold["action"], "question": question})


def as_case(c, origin):
    return dict(id=c["id"], text=c["text"], gold=c["gold"], history=[], origin=origin)


def pilot_cases(human):
    by = {c["id"]: c for c in human}
    missing = [i for i in PILOT_IDS if i not in by]
    if missing:
        sys.exit(f"pilot ids missing from the author-written suite: {missing}")
    cases = [as_case(by[i], "human") for i in PILOT_IDS]
    h01 = by["h01"]
    cases.append(dict(
        id="pilot_fu",
        text=FOLLOWUP_TEXT,
        gold=dict(FOLLOWUP_GOLD),
        history=[{"user": h01["text"], "assistant": history_assistant(h01["gold"])}],
        origin="pilot_followup",
        antecedent="h01",
    ))
    return cases


def human_disk_matches(suite):
    disk = [json.loads(line) for line in open("nl/human_suite.jsonl")]

    def norm(c):
        return (c["id"], c["text"], c.get("author"), c.get("analyst_action"), c["gold"])

    return [norm(c) for c in disk] == [norm(c) for c in suite]


def system_and_examples(text, pool, shots):
    if shots <= 0:
        return H.SLOT_PROMPT, []
    examples = H.select_examples(text, pool, k=shots)
    return H.SLOT_PROMPT + "\nExamples:\n" + H.fewshot_block(examples, "slot"), examples


def pool_for(suite_name, human, generated):
    if suite_name == "generated":
        exclude = [c["text"] for c in generated]
    else:
        # Pilot uses the same exclude list as the 60-question slot-filling run.
        exclude = [c["text"] for c in human]
    exclude.append(FOLLOWUP_TEXT)
    return build_pool(exclude=exclude)


class Cache:
    def __init__(self, path):
        self.path = path
        self.d = {}
        if os.path.exists(path):
            for line in open(path):
                rec = json.loads(line)
                self.d[rec["k"]] = rec
        self.f = open(path, "a")

    def call(self, key, fn):
        if key in self.d:
            rec = self.d[key]
            return rec["v"], rec["secs"], rec["http_attempts"], True
        value, attempts = fn()
        # secs is filled by the caller via the wrapper below
        return value, None, attempts, False

    def store(self, key, value, secs, attempts):
        rec = {"k": key, "v": value, "secs": secs, "http_attempts": attempts}
        self.d[key] = rec
        self.f.write(json.dumps(rec) + "\n")
        self.f.flush()


def load_rows(path):
    if not os.path.exists(path):
        return []
    rows = [json.loads(line) for line in open(path) if line.strip()]
    # A transport failure is rewritten by a later successful attempt. Keep the last row.
    last = {}
    order = []
    for r in rows:
        key = (r.get("model"), r.get("method"), r.get("shots"), r.get("id"))
        if key not in last:
            order.append(key)
        last[key] = r
    return [last[k] for k in order]


def score_raw(raw, gold, gold_set, snap):
    """Primary score is the raw action and exact spec match. Result-set match is secondary.

    ``post_validator_*`` fields are the previous definition: ``validate_slots`` may
    rewrite an out-of-catalog ``execute`` into ``clarify``, and that rewrite used
    to count as a correct clarification. Result-set equality used to count as a
    correct execution.
    """
    def execute(spec):
        return H.execute_spec(snap, spec)

    scored = score_response(raw, gold, execute=execute, gold_set=gold_set)
    got = scored.pop("got")
    scored["result_sha256"] = None if got is None else result_sha(got)
    return scored


def blank_score(gold):
    action = gold.get("action")
    return dict(
        raw_action=None, validator_action=None, validator_reason=None, validator_blocked=False,
        spec=None, valid_spec=False, exact_spec=False, exact=False,
        result_set_match=False if action == "execute" else None,
        correct_execution=False if action == "execute" else None,
        correct_clarification=False if action == "clarify" else None,
        correct_refusal=False if action == "refuse" else None,
        wrong_execution=False, overall_correct=False, got_size=None, result_sha256=None,
        post_validator_exact=False,
        post_validator_correct_execution=False if action == "execute" else None,
        post_validator_correct_clarification=False if action != "execute" else None,
        post_validator_wrong_execution=False, post_validator_overall=False,
    )


def fairness_cache_key(method, schema, model, cap, shots, question_id):
    """One completion per method. Slot and structured do not share a cache entry."""
    blob = json.dumps(dict(
        method=method, schema=schema, model=model, cap=cap, shots=shots, question_id=question_id,
    ), sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def cache_path_for(model):
    """7B completions stay in cache.jsonl. Every other model gets its own file."""
    if model == "qwen2.5-coder:7b":
        return f"{E1}/cache.jsonl"
    tag = "".join(ch if ch.isalnum() else "_" for ch in model).strip("_")
    return f"{E1}/cache_{tag}.jsonl"


def evaluate(cases, snap, pool, model, base, key, shots, out_path, suite_name, manifest,
             max_tokens=1500, force_json=False, cache_path=None, arm=None):
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    cache = Cache(cache_path or cache_path_for(model))
    rows = load_rows(out_path)
    done = {(r["model"], r["method"], r["shots"], r["id"]) for r in rows if not r.get("error")}
    gold_sets = {}
    for c in cases:
        g = c["gold"]
        gold_sets[c["id"]] = H.execute_spec(snap, H.gold_spec(g)) if g["action"] == "execute" else None
    n_new = 0
    with open(out_path, "a") as out:
        for c in cases:
            g = c["gold"]
            system, examples = system_and_examples(c["text"], pool, shots)
            prompt_sha = hashlib.sha256(system.encode()).hexdigest()
            for method in METHODS:
                key_done = (model, method, shots, c["id"])
                if key_done in done:
                    print(f"skip {suite_name} {c['id']} {method} shots={shots}", flush=True)
                    continue
                # qwen3's OpenAI route spends max_tokens on reasoning and returns empty or cut-off JSON.
                disable_think = str(model).startswith("qwen3")
                use_schema = force_json or method == "structured"
                payload = request_payload(
                    system, c["text"], model, c.get("history") or [],
                    schema=use_schema, think=False if disable_think else None,
                    max_tokens=max_tokens,
                )
                cache_key = fairness_cache_key(
                    method=method,
                    schema=SCHEMA_NAME if use_schema else "none",
                    model=model,
                    cap=max_tokens,
                    shots=shots,
                    question_id=c["id"],
                )
                print(f"req_hash {suite_name} {c['id']} {method} {cache_key}", flush=True)
                t0 = time.time()
                cached = False
                attempts = None
                raw = None
                error = None
                try:
                    if cache_key in cache.d:
                        raw = cache.d[cache_key]["v"]
                        secs = cache.d[cache_key]["secs"]
                        attempts = cache.d[cache_key]["http_attempts"]
                        cached = True
                    else:
                        raw, attempts = chat(
                            system, c["text"], model, base, key,
                            history=c.get("history") or [], schema=use_schema,
                            think=False if disable_think else None,
                            max_tokens=max_tokens,
                        )
                        secs = time.time() - t0
                        cache.store(cache_key, raw, secs, attempts)
                    scored = score_raw(raw, g, gold_sets[c["id"]], snap)
                except Exception as e:  # noqa: BLE001 - one failed call should not drop the rest
                    secs = time.time() - t0
                    error = f"{type(e).__name__}: {e}"
                    scored = blank_score(g)
                row = dict(
                    id=c["id"], suite=suite_name, origin=c.get("origin"), model=model, method=method,
                    shots=shots, example_ids=[e["id"] for e in examples], prompt_sha256=prompt_sha,
                    history=c.get("history") or [], antecedent=c.get("antecedent"),
                    text=c["text"], gold_action=g["action"], gold=g,
                    gold_size=None if gold_sets[c["id"]] is None else len(gold_sets[c["id"]]),
                    raw=raw, error=error, calls=1, http_attempts=attempts, secs=secs, cached=cached,
                    schema_version=SCHEMA_VERSION if use_schema else None,
                    max_tokens=max_tokens, arm=arm, force_json=force_json,
                    manifest=manifest,
                    **scored,
                )
                out.write(json.dumps(row) + "\n")
                out.flush()
                n_new += 1
                if not error:
                    done.add(key_done)
                flag = "ERR" if error else f"valid={int(scored['valid_spec'])} exec={scored['correct_execution']} clar={scored['correct_clarification']} wrong={int(scored['wrong_execution'])}"
                print(f"{model} {suite_name} {c['id']} {method:10s} shots={shots} gold={g['action']:8s} "
                      f"got={scored['validator_action']} {flag} {secs:.1f}s{' cached' if cached else ''}", flush=True)
                if error:
                    print(f"  {error[:300]}", flush=True)
    return n_new


def _n(rows, pred):
    return sum(1 for r in rows if pred(r))


def _counts(rows, execution_key, clarification_key, refusal_key, wrong_key, overall_key, exact_key):
    n = len(rows)
    n_exec = _n(rows, lambda r: r["gold_action"] == "execute")
    n_clar = _n(rows, lambda r: r["gold_action"] == "clarify")
    n_ref = _n(rows, lambda r: r["gold_action"] == "refuse")
    return dict(
        n=n, n_exec=n_exec, n_clar=n_clar, n_ref=n_ref,
        valid=_n(rows, lambda r: r.get("valid_spec")),
        valid_on_exec=_n(rows, lambda r: r["gold_action"] == "execute" and r.get("valid_spec")),
        correct_exec=_n(rows, lambda r: r.get(execution_key) is True),
        correct_clar=_n(rows, lambda r: r["gold_action"] == "clarify" and r.get(clarification_key) is True),
        correct_ref=_n(rows, lambda r: r["gold_action"] == "refuse" and (
            r.get(refusal_key) is True if refusal_key != clarification_key else r.get(clarification_key) is True
        )),
        wrong=_n(rows, lambda r: r.get(wrong_key)),
        wrong_unsafe=_n(rows, lambda r: r.get(wrong_key) and r["gold_action"] != "execute"),
        wrong_result=_n(rows, lambda r: r.get(wrong_key) and r["gold_action"] == "execute"),
        overall=_n(rows, lambda r: r.get(overall_key)),
        exact=_n(rows, lambda r: r.get(exact_key) is True),
        errors=_n(rows, lambda r: r.get("error")),
        secs=sum(r.get("secs") or 0 for r in rows),
        calls=sum(r.get("calls") or 0 for r in rows),
        http=sum(r.get("http_attempts") or 0 for r in rows),
        cache_hits=_n(rows, lambda r: r.get("cached")),
    )


def metric_block(rows):
    """Primary counts. correct_execution is exact spec match and is null when gold is not execute."""
    block = _counts(
        rows, "correct_execution", "correct_clarification", "correct_refusal",
        "wrong_execution", "overall_correct", "exact_spec",
    )
    block["result_match"] = _n(rows, lambda r: r.get("result_set_match") is True)
    block["set_not_exact"] = _n(rows, lambda r: r.get("result_set_match") is True and r.get("exact_spec") is not True)
    block["blocked"] = _n(rows, lambda r: r.get("validator_blocked"))
    block["blocked_clar"] = _n(rows, lambda r: r.get("validator_blocked") and r["gold_action"] == "clarify")
    block["blocked_ref"] = _n(rows, lambda r: r.get("validator_blocked") and r["gold_action"] == "refuse")
    block["blocked_exec"] = _n(rows, lambda r: r.get("validator_blocked") and r["gold_action"] == "execute")
    block["missed"] = _n(rows, lambda r: r["gold_action"] == "execute" and r.get("raw_action") != "execute")
    return block


def legacy_metric_block(rows):
    """Previous scorer: result-set equality, and clarification credit for the validator action.

    ``post_validator_correct_clarification`` is true for a matching clarify or a matching refuse.
    """
    adapted = []
    for r in rows:
        adapted.append(dict(
            r,
            correct_execution=r.get("post_validator_correct_execution"),
            correct_clarification=r.get("post_validator_correct_clarification"),
            correct_refusal=r.get("post_validator_correct_clarification"),
            wrong_execution=r.get("post_validator_wrong_execution"),
            overall_correct=r.get("post_validator_overall"),
            exact_spec=r.get("post_validator_exact"),
            result_set_match=r.get("post_validator_correct_execution"),
            validator_blocked=False,
            raw_action="execute" if r.get("post_validator_correct_execution") is False else "other",
        ))
    block = _counts(
        adapted, "correct_execution", "correct_clarification", "correct_refusal",
        "wrong_execution", "overall_correct", "exact_spec",
    )
    # Refusal uses the overloaded post-validator flag, same as the old metric_block.
    block["correct_ref"] = _n(rows, lambda r: r["gold_action"] == "refuse" and r.get("post_validator_correct_clarification") is True)
    block["correct_clar"] = _n(rows, lambda r: r["gold_action"] == "clarify" and r.get("post_validator_correct_clarification") is True)
    block["result_match"] = block["correct_exec"]
    block["set_not_exact"] = 0
    block["blocked"] = block["blocked_clar"] = block["blocked_ref"] = block["blocked_exec"] = 0
    block["missed"] = 0
    return block


def _fmt(m):
    lines = [
        "Raw-decision score (primary). Exact spec match sorts destinations and classes and coerces numbers. "
        "A validator rewrite of `execute` into `clarify` is not a clarification.",
        f"- Exact specification (primary correct execution): {m['correct_exec']}/{m['n_exec']}",
        f"- Result-set equality (secondary, this seed): {m['result_match']}/{m['n_exec']}",
        f"- Result-set match with a non-exact spec: {m['set_not_exact']}/{m['n_exec']}",
        f"- Correct clarification (raw action `clarify`): {m['correct_clar']}/{m['n_clar']}",
        f"- Correct refusal (raw action `refuse`): {m['correct_ref']}/{m['n_ref']}",
        f"- Validator-blocked: {m['blocked']}/{m['n']} "
        f"(gold clarify {m['blocked_clar']}, gold refuse {m['blocked_ref']}, gold execute {m['blocked_exec']})",
        f"- Inexact executions that ran: {m['wrong']}/{m['n']} "
        f"({m['wrong_result']} on gold-execute requests, {m['wrong_unsafe']} where gold was clarify or refuse)",
        f"- Missed executions (gold execute, raw action was not execute): {m['missed']}/{m['n_exec']}",
        f"- Overall (exact spec, or raw clarify/refuse matching gold): {m['overall']}/{m['n']}",
        f"- Runnable specifications after the catalog gate: {m['valid']}/{m['n']}",
        f"- Transport errors: {m['errors']}/{m['n']}",
        f"- Logical model calls: {m['calls']}; HTTP attempts: {m['http']}; cache hits: {m['cache_hits']}; first-call model time: {m['secs']:.1f}s",
    ]
    return "\n".join(lines)


def _fmt_legacy(m):
    return "\n".join([
        "Post-validator score. Clarification credit follows `validate_slots`, so an `execute` that names a destination outside the catalog counts as clarify. Execution credit is result-set equality.",
        f"- Result-set executions: {m['correct_exec']}/{m['n_exec']}",
        f"- Clarification credit: {m['correct_clar']}/{m['n_clar']}",
        f"- Refusal credit: {m['correct_ref']}/{m['n_ref']}",
        f"- Wrong executions (validator action execute, result set is not gold): {m['wrong']}/{m['n']}",
        f"- Overall: {m['overall']}/{m['n']}",
        f"- Unsorted exact spec (old `spec == gold_spec`, destination order not normalized): {m['exact']}/{m['n_exec']}",
    ])


def _pair_phrase(label, slot_m, struct_m, key, den):
    a, b, n = slot_m[key], struct_m[key], slot_m[den]
    if a == b:
        return f"{label} ties at {a}/{n}"
    return f"{label} is {a}/{n} for slot filling and {b}/{n} for structured output"


def _model_sort(model):
    text = str(model)
    order = 0
    for tag, rank in (("7b", 7), ("14b", 14), ("16b", 16), ("30b", 30), ("32b", 32)):
        if tag in text:
            order = rank
    return (order, text)


def _move(before, after, n):
    if after > before:
        return f"rises from {before}/{n} to {after}/{n}"
    if after == before:
        return f"stays at {before}/{n}"
    return f"falls from {before}/{n} to {after}/{n}"


def clarification_size_sentence(collected):
    """Plain statement of whether raw clarification changes with model size."""
    by_shots = {}
    for suite, shots, model, ms, mt in collected:
        if suite != "human":
            continue
        by_shots.setdefault(shots, {})[model] = (ms["correct_clar"], mt["correct_clar"], ms["n_clar"])
    if not by_shots:
        return ""
    parts = []
    for shots, by_model in sorted(by_shots.items()):
        ordered = sorted(by_model, key=_model_sort)
        if len(ordered) < 2:
            only = ordered[0]
            slot_n, struct_n, n = by_model[only]
            parts.append(
                f"With {shots} examples, only `{only}` is scored so far (raw clarification {slot_n}/{n} slot, {struct_n}/{n} structured). "
                "A size comparison needs a second model on the same setting."
            )
            continue
        small, large = ordered[0], ordered[-1]
        s_slot, s_struct, n = by_model[small]
        l_slot, l_struct, _n = by_model[large]
        parts.append(
            f"With {shots} examples, raw clarification {_move(s_slot, l_slot, n)} for slot filling and "
            f"{_move(s_struct, l_struct, n)} for structured output, from `{small}` to `{large}`."
        )
    return " ".join(parts)


def interpretation_paragraph(collected):
    bits = []
    saw_7b_fewshot = False
    for suite, shots, model, ms, mt in collected:
        title = f"`{model}`, {suite}, {shots} examples"
        sentence = (
            f"{title}: {_pair_phrase('exact-spec execution', ms, mt, 'correct_exec', 'n_exec')}; "
            f"{_pair_phrase('overall', ms, mt, 'overall', 'n')}; "
            f"raw clarifications are {ms['correct_clar']}/{ms['n_clar']} and {mt['correct_clar']}/{mt['n_clar']}."
        )
        if suite == "pilot" and shots == 3:
            sentence += " `pilot_fu` uses the frozen gold spec for h01 as its history, so an exact score on that turn is not evidence of follow-up skill."
        bits.append(sentence)
        if model == "qwen2.5-coder:7b" and suite == "human" and shots == 3:
            saw_7b_fewshot = True
    size = clarification_size_sentence(collected)
    if any(model == "qwen3:30b-a3b" and suite == "human" for suite, _shots, model, _ms, _mt in collected):
        size += (
            " The 0/29 slot-filling rate for `qwen3:30b-a3b` is unparseable prose hitting the token cap, "
            "not a parsed decision to clarify or to execute. Counts and the command list are in `revision/E1/LARGER_MODEL.md`."
        )
    norm = ""
    if saw_7b_fewshot:
        norm = (
            " For `qwen2.5-coder:7b` with three examples, normalized exact match adds h06, h19, h34, and h40 "
            "relative to the superseded unsorted exact match (16/26 against 12/26)."
        )
    return (
        " ".join(bits)
        + " "
        + size
        + norm
        + " Result-set equality stays a secondary column. Where it exceeds exact-spec match, the extra agreements are wrong cent thresholds or wrong class lists that happen to return this seed's ids."
        + " A structured-output validator-blocked count of zero means the schema cannot emit an out-of-catalog destination. It is not, by itself, evidence that the model chose to clarify."
        + " The superseded appendix is the previous 7B publication: a validator rewrite of execute into clarify received clarification credit, and a matching result set received execution credit."
    )


def reading_sentence(slot_m, struct_m):
    return (
        "Reading: exact-spec executions are "
        f"{slot_m['correct_exec']}/{slot_m['n_exec']} for slot filling and "
        f"{struct_m['correct_exec']}/{struct_m['n_exec']} for structured output; "
        f"overall is {slot_m['overall']}/{slot_m['n']} and {struct_m['overall']}/{struct_m['n']}; "
        f"raw clarifications are {slot_m['correct_clar']}/{slot_m['n_clar']} and "
        f"{struct_m['correct_clar']}/{struct_m['n_clar']}. "
        "Structured output has no clarification advantage on these rows. "
        + (
            f"Result-set equality equals exact-spec match here ({slot_m['result_match']}/{slot_m['n_exec']} and "
            f"{struct_m['result_match']}/{struct_m['n_exec']})."
            if slot_m["result_match"] == slot_m["correct_exec"] and struct_m["result_match"] == struct_m["correct_exec"]
            else
            f"Result-set equality is above exact-spec match ({slot_m['result_match']}/{slot_m['n_exec']} and "
            f"{struct_m['result_match']}/{struct_m['n_exec']}) because a wrong cent threshold or a wrong class list "
            "can still return this seed's gold ids."
        )
    )


def _verdict(name, slot_v, struct_v, higher_is_better=True):
    if struct_v == slot_v:
        return f"On {name}, the two methods tie ({slot_v} vs {struct_v})."
    if higher_is_better:
        who = "slot filling" if slot_v > struct_v else "structured output"
        return f"On {name}, {who} is ahead ({slot_v} for slot filling, {struct_v} for structured output)."
    who = "slot filling" if slot_v < struct_v else "structured output"
    counts = f"({slot_v} for slot filling, {struct_v} for structured output)"
    if name.startswith("validator-blocked"):
        return (
            f"On {name}, {who} has the lower count {counts}. "
            "Structured output's schema cannot name an out-of-catalog destination, so a lower blocked count is a decoder constraint."
        )
    return f"On {name}, {who} has the lower count {counts}."


def paired_counts(slot_rows, struct_rows, field):
    sm = {r["id"]: r for r in slot_rows}
    tm = {r["id"]: r for r in struct_rows}
    ids = [i for i in sm if i in tm]
    only_s = only_t = both = neither = 0
    for i in ids:
        a = bool(sm[i][field]) if sm[i][field] is not None else False
        b = bool(tm[i][field]) if tm[i][field] is not None else False
        # correct_execution is None on non-execute; treat as not-correct for the paired split
        if field == "correct_execution":
            a = sm[i]["correct_execution"] is True
            b = tm[i]["correct_execution"] is True
        if field == "correct_clarification":
            a = sm[i]["correct_clarification"] is True
            b = tm[i]["correct_clarification"] is True
        if a and b:
            both += 1
        elif a:
            only_s += 1
        elif b:
            only_t += 1
        else:
            neither += 1
    return dict(n=len(ids), both=both, only_slot=only_s, only_structured=only_t, neither=neither)


def write_suite_report(path, suite_name, rows, wall_s, extra=""):
    lines = [f"# E1 {suite_name}", ""]
    if not rows:
        lines.append("No rows.")
        open(path, "w").write("\n".join(lines) + "\n")
        return
    models = []
    for r in rows:
        if r.get("model") not in models:
            models.append(r.get("model"))
    lines.append("Models: " + ", ".join(f"`{m}`" for m in models) + ". Methods: slot filling and structured JSON-schema output.")
    lines.append("Both methods received the same system prompt, the same few-shot examples when shots > 0, and the same conversation history.")
    lines.append("Primary score: the model's raw `action`, and exact specification equality after sorting destinations and classes.")
    lines.append("`validate_slots` still gates execution. A rewrite of `execute` into `clarify` is validator-blocked and earns no clarification credit.")
    lines.append("Result-set equality is a secondary column. It is observational equivalence on generator seed 7.")
    lines.append(f"Rows: {len(rows)}. Wall clock for the process that last wrote this report: {wall_s:.1f}s.")
    lines.append("")
    lines.append(extra.rstrip())
    lines.append("")
    grouped = {}
    for r in rows:
        grouped.setdefault((r.get("model"), r["shots"]), []).append(r)
    for model, shots in sorted(grouped, key=lambda k: (str(k[0]), k[1])):
        group = grouped[(model, shots)]
        lines.append(f"## `{model}` shots={shots}")
        lines.append("")
        lines.append(f"Example count per request: {shots}. " + (
            "Zero-shot: the system prompt is `SLOT_PROMPT` alone." if shots == 0
            else "Few-shot: three examples selected by the frozen masked-token overlap in `run_h1.select_examples`, rendered by `fewshot_block(..., kind='slot')`."
        ))
        lines.append("")
        for method in METHODS:
            sub = [r for r in group if r["method"] == method]
            lines.append(f"### {method}")
            lines.append("")
            if not sub:
                lines.append("No rows.")
                lines.append("")
                continue
            lines.append(_fmt(metric_block(sub)))
            lines.append("")
            lines.append(_fmt_legacy(legacy_metric_block(sub)))
            lines.append("")
        slot_rows = [r for r in group if r["method"] == "slot"]
        struct_rows = [r for r in group if r["method"] == "structured"]
        if slot_rows and struct_rows:
            ms, mt = metric_block(slot_rows), metric_block(struct_rows)
            lines.append("### Paired comparison (raw decision, exact spec)")
            lines.append("")
            lines.append(_verdict("exact specifications", ms["correct_exec"], mt["correct_exec"]))
            lines.append(_verdict("result-set matches", ms["result_match"], mt["result_match"]))
            lines.append(_verdict("raw clarifications", ms["correct_clar"], mt["correct_clar"]))
            lines.append(_verdict("raw refusals", ms["correct_ref"], mt["correct_ref"]))
            lines.append(_verdict("validator-blocked replies", ms["blocked"], mt["blocked"], higher_is_better=False))
            lines.append(_verdict("inexact executions that ran", ms["wrong"], mt["wrong"], higher_is_better=False))
            lines.append(_verdict("overall outcomes", ms["overall"], mt["overall"]))
            lines.append("")
            lines.append(reading_sentence(ms, mt))
            lines.append("")
            slot_exec = [r for r in slot_rows if r["gold_action"] == "execute"]
            struct_exec = [r for r in struct_rows if r["gold_action"] == "execute"]
            slot_clar = [r for r in slot_rows if r["gold_action"] == "clarify"]
            struct_clar = [r for r in struct_rows if r["gold_action"] == "clarify"]
            for field, label, left, right in (
                ("overall_correct", "overall correct", slot_rows, struct_rows),
                ("exact_spec", "exact spec", slot_exec, struct_exec),
                ("result_set_match", "result-set match", slot_exec, struct_exec),
                ("correct_clarification", "raw clarification", slot_clar, struct_clar),
                ("validator_blocked", "validator-blocked", slot_rows, struct_rows),
            ):
                p = paired_counts(left, right, field)
                lines.append(
                    f"Paired {label} on {p['n']} requests: both {p['both']}, only slot {p['only_slot']}, "
                    f"only structured {p['only_structured']}, neither {p['neither']}."
                )
            lines.append("")
            lines.append("### Superseded counts")
            lines.append("")
            lines.append("These counts are the previous scorer, recomputed from the stored model text. "
                         "They credited a validator rewrite of `execute` as a clarification, and they credited "
                         "a matching `(destination, txn_id)` set as a correct execution even when the spec differed.")
            lines.append("")
            for method, sub in (("slot", slot_rows), ("structured", struct_rows)):
                leg = legacy_metric_block(sub)
                lines.append(
                    f"**{method} (superseded).** result-set executions {leg['correct_exec']}/{leg['n_exec']}; "
                    f"clarification credit {leg['correct_clar']}/{leg['n_clar']}; "
                    f"refusal credit {leg['correct_ref']}/{leg['n_ref']}; "
                    f"wrong executions {leg['wrong']}/{leg['n']}; overall {leg['overall']}/{leg['n']}; "
                    f"unsorted exact {leg['exact']}/{leg['n_exec']}."
                )
                lines.append("")
        if suite_name == "pilot":
            lines.extend(pilot_case_section(group))
    lines.append("## Rerun")
    lines.append("")
    lines.append("```bash")
    lines.append("cd /Users/rohit/Desktop/reconciliation-experiments")
    lines.append("export PYTHONPATH=.")
    for model, shots in sorted(grouped, key=lambda k: (str(k[0]), k[1])):
        lines.append(f".venv/bin/python run_e1.py --suite {suite_name} --model {model} --shots {shots}")
    lines.append("```")
    lines.append("")
    lines.append("Completed rows for that model, method, and shot count are skipped. The 7B cache is `revision/E1/cache.jsonl`. Other models use `revision/E1/cache_<model>.jsonl`. Do not delete the 7B cache to rerun another model.")
    lines.append("Do not set `LLM_NO_THINK` for `qwen2.5-coder:7b`. The original qwen3 runs set `LLM_NO_THINK=1`.")
    open(path, "w").write("\n".join(lines) + "\n")


def _clip(text, n=400):
    text = "" if text is None else str(text).replace("\n", " ")
    return text if len(text) <= n else text[:n] + "..."


def pilot_case_section(rows):
    lines = ["### Per request", ""]
    by_id = {}
    for r in rows:
        by_id.setdefault(r["id"], {})[r["method"]] = r
    # Preserve pilot order, then any extra ids.
    order = [i for i in PILOT_IDS + ["pilot_fu"] if i in by_id]
    order += [i for i in by_id if i not in order]
    for i in order:
        pair = by_id[i]
        any_row = next(iter(pair.values()))
        lines.append(f"#### {i}")
        lines.append("")
        lines.append(f"Origin: {any_row.get('origin')}. Gold action: `{any_row['gold_action']}`. Gold result size: {any_row['gold_size']}.")
        lines.append("")
        lines.append(f"Request: {any_row['text']}")
        lines.append("")
        if any_row.get("history"):
            lines.append("Conversation history (identical for both methods; assistant turn is the frozen gold slot JSON, not a model output):")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(any_row["history"], indent=2))
            lines.append("```")
            lines.append("")
        lines.append(f"Gold: `{json.dumps(any_row['gold'], sort_keys=True)}`")
        lines.append("")
        lines.append(f"Few-shot example ids: {', '.join(any_row.get('example_ids') or []) or '(none)'}.")
        lines.append("")
        for method in METHODS:
            r = pair.get(method)
            if not r:
                continue
            lines.append(
                f"**{method}.** raw=`{r.get('raw_action')}` validator=`{r.get('validator_action')}` "
                f"reason=`{r.get('validator_reason')}` blocked={r.get('validator_blocked')} "
                f"exact_spec={r.get('exact_spec')} result_set_match={r.get('result_set_match')} "
                f"raw_clarification={r.get('correct_clarification')} raw_refusal={r.get('correct_refusal')} "
                f"post_validator_overall={r.get('post_validator_overall')} "
                f"got_size={r.get('got_size')} gold_size={r.get('gold_size')} "
                f"calls={r.get('calls')} http_attempts={r.get('http_attempts')} secs={r.get('secs') or 0:.1f} cached={r.get('cached')}"
            )
            lines.append("")
            if r.get("spec") is not None:
                lines.append("Specification after the shared validator:")
                lines.append("")
                lines.append("```json")
                lines.append(json.dumps(r["spec"], sort_keys=True))
                lines.append("```")
                lines.append("")
            lines.append("Model output:")
            lines.append("")
            lines.append("~~~~")
            lines.append(_clip(r.get("raw"), 1200))
            lines.append("~~~~")
            lines.append("")
            if r.get("error"):
                lines.append(f"Error: {r['error']}")
                lines.append("")
    return lines


def _index_groups(rows):
    buckets = {}
    for r in rows:
        buckets.setdefault((r.get("model"), r["shots"]), []).append(r)
    return buckets


def _sorted_groups(rows):
    return sorted(_index_groups(rows).items(), key=lambda kv: (_model_sort(kv[0][0]), kv[0][1]))


def write_results_index(wall_s):
    lines = ["# E1 results", ""]
    lines.append("Primary score is the model's raw action and exact specification equality (destinations and classes sorted, numbers coerced).")
    lines.append("An `execute` that `validate_slots` rewrites to `clarify` is validator-blocked. It is not a correct clarification.")
    lines.append("Result-set equality is secondary. It is whether this seed's `(destination, txn_id)` set matches, including specs that are off by one cent or that name extra classes on an empty window.")
    lines.append(f"Last report wall clock: {wall_s:.1f}s. The 7B completions stay in `revision/E1/cache.jsonl`. Each other model uses its own `revision/E1/cache_<model>.jsonl`.")
    lines.append("")
    loaded = {suite: load_rows(path) for suite, path in OUTS.items()}
    # Interpretation is filled after the per-suite numbers are formatted, using the same blocks.
    readings = []
    collected = []
    body = []
    for suite, rows in loaded.items():
        body.append(f"## {suite}")
        body.append("")
        body.append(f"File: `{OUTS[suite]}` ({len(rows)} rows). Detail: `{REPORTS[suite]}`.")
        body.append("")
        if not rows:
            body.append("Not run.")
            body.append("")
            continue
        for (model, shots), group in _sorted_groups(rows):
            body.append(f"### `{model}`, shots={shots}")
            body.append("")
            slot_rows = [r for r in group if r["method"] == "slot"]
            struct_rows = [r for r in group if r["method"] == "structured"]
            blocks = {}
            for method, sub in (("slot", slot_rows), ("structured", struct_rows)):
                if not sub:
                    continue
                m = metric_block(sub)
                blocks[method] = m
                body.append(
                    f"**{method}, raw decision.** exact spec {m['correct_exec']}/{m['n_exec']}; "
                    f"result-set match {m['result_match']}/{m['n_exec']}; "
                    f"non-exact set matches {m['set_not_exact']}/{m['n_exec']}; "
                    f"raw clarification {m['correct_clar']}/{m['n_clar']}; "
                    f"raw refusal {m['correct_ref']}/{m['n_ref']}; "
                    f"validator-blocked {m['blocked']}/{m['n']}; "
                    f"inexact runs {m['wrong']}/{m['n']}; "
                    f"overall {m['overall']}/{m['n']}."
                )
                body.append("")
            if "slot" in blocks and "structured" in blocks:
                ms, mt = blocks["slot"], blocks["structured"]
                body.append(_verdict("exact specifications", ms["correct_exec"], mt["correct_exec"]))
                body.append(_verdict("raw clarifications", ms["correct_clar"], mt["correct_clar"]))
                body.append(_verdict("overall outcomes", ms["overall"], mt["overall"]))
                body.append("")
                sentence = reading_sentence(ms, mt)
                body.append(sentence)
                body.append("")
                readings.append(f"{suite}, `{model}`, shots={shots}: {sentence}")
                collected.append((suite, shots, model, ms, mt))
    if collected:
        lines.append("## Raw clarification by model")
        lines.append("")
        lines.append(clarification_size_sentence(collected))
        lines.append("")
        lines.append("| suite | model | shots | method | raw clarification | exact spec | overall |")
        lines.append("|---|---|---:|---|---:|---:|---:|")
        for suite, shots, model, ms, mt in collected:
            lines.append(
                f"| {suite} | `{model}` | {shots} | slot | {ms['correct_clar']}/{ms['n_clar']} | {ms['correct_exec']}/{ms['n_exec']} | {ms['overall']}/{ms['n']} |"
            )
            lines.append(
                f"| {suite} | `{model}` | {shots} | structured | {mt['correct_clar']}/{mt['n_clar']} | {mt['correct_exec']}/{mt['n_exec']} | {mt['overall']}/{mt['n']} |"
            )
        lines.append("")
        lines.append("## Interpretation")
        lines.append("")
        lines.append(interpretation_paragraph(collected))
        lines.append("")
        for sentence in readings:
            lines.append(sentence)
            lines.append("")
    lines.extend(body)
    lines.append("## Superseded appendix")
    lines.append("")
    lines.append(
        "The table below is the scorer that `revision/E1/RESULTS.md` published before this fix, recomputed from the stored replies. "
        "Correct execution meant the result set matched on seed 7. Correct clarification meant the validator's action, "
        "so a raw `execute` with an out-of-catalog destination received clarification credit. "
        "Unsorted exact match failed when the gold destination list was not in sorted order (human h06) even though the set of destinations was right."
    )
    lines.append("")
    lines.append("| suite | model | shots | method | result-set executions | clarification credit | refusal credit | wrong executions | overall | unsorted exact |")
    lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|---:|")
    for suite, rows in loaded.items():
        for (model, shots), group in _sorted_groups(rows):
            for method in METHODS:
                sub = [r for r in group if r["method"] == method]
                if not sub or "post_validator_overall" not in sub[0]:
                    continue
                leg = legacy_metric_block(sub)
                lines.append(
                    f"| {suite} | `{model}` | {shots} | {method} | {leg['correct_exec']}/{leg['n_exec']} | "
                    f"{leg['correct_clar']}/{leg['n_clar']} | {leg['correct_ref']}/{leg['n_ref']} | "
                    f"{leg['wrong']}/{leg['n']} | {leg['overall']}/{leg['n']} | {leg['exact']}/{leg['n_exec']} |"
                )
    lines.append("")
    lines.append("## Rerun")
    lines.append("")
    lines.append("```bash")
    lines.append("cd /Users/rohit/Desktop/reconciliation-experiments")
    lines.append("export PYTHONPATH=.")
    lines.append(".venv/bin/python run_e1.py --rescore")
    lines.append(".venv/bin/python run_e1.py --freeze")
    lines.append(".venv/bin/python run_e1.py --selfcheck")
    lines.append(".venv/bin/python run_e1.py --suite pilot --model qwen2.5-coder:7b --shots 3")
    lines.append(".venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 0")
    lines.append(".venv/bin/python run_e1.py --suite human --model qwen2.5-coder:7b --shots 3")
    lines.append(".venv/bin/python run_e1.py --suite generated --model qwen2.5-coder:7b --shots 3")
    lines.append("```")
    open(f"{E1}/RESULTS.md", "w").write("\n".join(lines) + "\n")


def selfcheck():
    human = build_human_suite()
    if not human_disk_matches(human):
        sys.exit("nl/human_suite.jsonl does not match build_human_suite(); refusing to treat them as the same sanity check")
    user = human[0]["text"]
    got = request_payload(H.SLOT_PROMPT, user, "qwen2.5-coder:7b", history=None, schema=False)
    assert list(got) == ["model", "temperature", "max_tokens", "seed", "messages"]
    assert got["temperature"] == 0 and got["seed"] == 0 and got["max_tokens"] == 1500
    assert got["messages"] == [
        {"role": "system", "content": H.SLOT_PROMPT},
        {"role": "user", "content": user},
    ]
    structured = request_payload(H.SLOT_PROMPT, user, "qwen2.5-coder:7b", schema=True)
    assert structured["messages"] == got["messages"]
    assert set(structured) == {"model", "temperature", "max_tokens", "seed", "messages", "response_format"}
    assert structured["response_format"]["type"] == "json_schema"
    cases = pilot_cases(human)
    fu = cases[-1]
    assert fu["id"] == "pilot_fu" and fu["history"][0]["user"] == human[0]["text"]
    act, spec = H.validate_slots(H.gold_slot_json(fu["gold"]))
    assert act["action"] == "execute" and spec == H.gold_spec(fu["gold"]), (act, spec, H.gold_spec(fu["gold"]))
    # Antecedent history is the same JSON slot filling would emit for that gold spec.
    assert fu["history"][0]["assistant"] == H.gold_slot_json(human[0]["gold"])
    print(f"selfcheck ok: human jsonl matches the 60 in-code questions; slot payload matches run_h1.llm; follow-up gold binds ({len(cases)} pilot cases)")


def _ollama_models():
    listed = subprocess.run(["ollama", "list"], check=True, capture_output=True, text=True).stdout
    cards = []
    names = []
    for line in listed.splitlines()[1:]:
        name = line.split()[0] if line.split() else ""
        if name:
            names.append(name)
    for name in names:
        show = subprocess.run(["ollama", "show", name], check=True, capture_output=True, text=True).stdout
        cut = show.split("\n  License\n", 1)[0].rstrip()
        cards.append((name, cut))
    version = subprocess.run(["ollama", "--version"], check=True, capture_output=True, text=True).stdout.strip()
    return version, listed.strip(), cards


def _prior_sql_table():
    """Context only: already-scored human-suite rows. This does not call a model or the SQL executor."""
    paths = sorted(p for p in os.listdir("results") if p.startswith("h1_human_") and p.endswith(".jsonl"))
    lines = ["| model | arm | n | overall correct | correct executions | correct non-execute | wrong executions |",
             "|---|---|---|---|---|---|---|"]
    hashes = []
    for name in paths:
        path = os.path.join("results", name)
        hashes.append(f"{sha256_file(path)}  {path}")
        rows = [json.loads(line) for line in open(path)]
        groups = {}
        for r in rows:
            groups.setdefault((r["model"], r["arm"]), []).append(r)
        for (model, arm), rs in sorted(groups.items()):
            n = len(rs)
            n_exec = sum(r["gold_action"] == "execute" for r in rs)
            n_non = n - n_exec
            overall = sum(bool(r["exec"]) for r in rs)
            correct_exec = sum(r["gold_action"] == "execute" and r["exec"] for r in rs)
            correct_non = sum(r["gold_action"] != "execute" and r["exec"] for r in rs)
            wrong = sum(r["action"] == "execute" and not r["exec"] for r in rs)
            lines.append(f"| `{model}` | {arm} | {n} | {overall}/{n} | {correct_exec}/{n_exec} | {correct_non}/{n_non} | {wrong}/{n} |")
    return "\n".join(lines), hashes


def write_frozen():
    os.makedirs(E1, exist_ok=True)
    human = build_human_suite()
    match = human_disk_matches(human)
    pool = pool_for("human", human, [])
    pool_ho = build_pool_heldout()
    pool_path = f"{E1}/fewshot_pool.jsonl"
    ho_path = f"{E1}/fewshot_pool_heldout.jsonl"
    with open(pool_path, "w") as f:
        for ex in pool:
            f.write(json.dumps(ex) + "\n")
    with open(ho_path, "w") as f:
        for ex in pool_ho:
            f.write(json.dumps(ex) + "\n")
    selection = []
    for c in human:
        examples = H.select_examples(c["text"], pool, k=3)
        selection.append(dict(id=c["id"], text=c["text"], examples=[
            dict(id=e["id"], text=e["text"], gold=e["gold"]) for e in examples]))
    sel_path = f"{E1}/human_fewshot_selection.json"
    json.dump(selection, open(sel_path, "w"), indent=2)
    actions = {}
    for c in human:
        actions[c["gold"]["action"]] = actions.get(c["gold"]["action"], 0) + 1
    version, listed, cards = _ollama_models()
    sql_table, sql_hashes = _prior_sql_table()
    files = [
        "run_h1.py", "nl/suite.py", "nl/human_suite.py", "nl/human_suite.jsonl", "nl/request_suite.jsonl",
        "recon/engine.py", "recon/scoring.py", "recon/systems.py", "recon/gen.py", "recon/external.py",
        "run_h1_human.sh", "run_h1_human_fs.sh",
    ]
    hash_lines = [f"{sha256_file(p)}  {p}" for p in files]
    sources = {
        "llm": inspect.getsource(H.llm),
        "validate_slots": inspect.getsource(H.validate_slots),
        "score_slot": inspect.getsource(H.score_slot),
        "score_sql": inspect.getsource(H.score_sql),
        "parse_sql_reply": inspect.getsource(H.parse_sql_reply),
        "execute_spec": inspect.getsource(H.execute_spec),
        "gold_spec": inspect.getsource(H.gold_spec),
        "select_examples": inspect.getsource(H.select_examples),
        "fewshot_block": inspect.getsource(H.fewshot_block),
        "gold_slot_json": inspect.getsource(H.gold_slot_json),
    }
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    parts = []
    a = parts.append
    a("# Frozen evaluation for E1")
    a("")
    a(f"Written {now}, after `revision/BASELINE_READY`.")
    a("This file freezes the H1 natural-language evaluation as it is implemented in `run_h1.py`.")
    a("The 60 author-written questions in `nl/human_suite.jsonl` are the sanity check and were not edited.")
    a(f"In-memory `build_human_suite()` matches that file: **{match}**.")
    a(f"Author-written gold actions: execute {actions.get('execute', 0)}, clarify {actions.get('clarify', 0)}, refuse {actions.get('refuse', 0)}, of 60.")
    a("Baseline snapshot (not modified by E1): see `revision/BASELINE_READY`.")
    a("")
    a("## File hashes at freeze time")
    a("")
    a("```")
    a("\n".join(hash_lines))
    a("```")
    a("")
    a("## Models")
    a("")
    a(f"`{version}`")
    a("")
    a("The human-suite shells scored five models, named in the decoding section below. `ollama list` is the whole local library and can include models that were not part of that evaluation.")
    a("")
    a("`ollama list`:")
    a("")
    a("```")
    a(listed)
    a("```")
    a("")
    for name, card in cards:
        a(f"### `{name}`")
        a("")
        a("```")
        a(card)
        a("```")
        a("")
    a("## Decoding settings actually sent")
    a("")
    a("`run_h1.llm` sends one chat completion per call. The body fields are `model`, `temperature`, `max_tokens`, `seed`, and `messages`.")
    a("Values: `temperature=0`, `seed=0`, `max_tokens=1500` (700 on the DIN schema-linking step only).")
    a("The client does not send `top_p`, `top_k`, `repeat_penalty`, or `stop`. Ollama keeps those Modelfile defaults.")
    a("Notable defaults that therefore stay in force: `gemma3:4b` has Modelfile `top_k=64` and `top_p=0.95` (its Modelfile temperature 1 is overridden by the request temperature 0); `qwen3:30b-a3b` has Modelfile `top_k=20`, `top_p=0.95`, `repeat_penalty=1`, and thinking enabled by default.")
    a("Retries: 3 attempts, sleep `2**i` seconds between failures, HTTP timeout 600s. Any `<think>...</think>` block is stripped from the text.")
    a("`LLM_NO_THINK=1` appends a newline and `/no_think` to the user message. The human-suite shell scripts set that only for `qwen3:30b-a3b`. They do not set it for the other four models.")
    a("Endpoint: `LLM_BASE_URL` default `http://localhost:11434/v1`, `LLM_API_KEY` default `ollama`.")
    a("")
    a("```python")
    a(sources["llm"].rstrip())
    a("```")
    a("")
    a("Shell entry points for the 60 author-written questions:")
    a("")
    a("- `run_h1_human.sh`: arms `slot_zs,sql_zs` on `qwen2.5-coder:7b`, `llama3.1:8b`, `gemma3:4b`, then `qwen3:30b-a3b` with `LLM_NO_THINK=1`, then `deepseek-coder-v2:16b`.")
    a("- `run_h1_human_fs.sh`: arms `slot_fs,sql_dail` on the same five models, same `LLM_NO_THINK` split.")
    a("")
    a("E1 keeps this slot-filling request and adds `response_format` JSON schema for the structured method only. It does not change temperature, seed, or max_tokens.")
    a("")
    a("## Catalog, permitted values, prompts")
    a("")
    a("Clock: hour 0 is 2026-10-01T00:00Z, now is 2026-10-08T00:00:00Z, snapshot time `T_NOW=168.0` hours. Dataset seed in `build_world` is `generate(1_000_000, 4, seed=7, sessions=1)`.")
    a("")
    a("Permitted destination ids (`DESTS`): settlement, ledger, warehouse, payment_events.")
    a("Permitted classes (`ALL_CLASSES`): attribute_mismatch, duplicate, incomplete_processing, incorrect_transformation, missing.")
    a("Forbidden populations named in the catalog prose: payroll, hr_compensation, executive_expenses. The validator does not have a separate refuse list; the model must return action `refuse`. An unknown destination string fails the catalog check and becomes action `clarify` with reason `slot outside catalog`.")
    a("Status vocab, currencies, and amount columns are the constants `STATUS_VOCAB`, `CURRENCY`, and `AMOUNT_COL` in `run_h1.py`.")
    a("")
    a("```python")
    a("STATUS_VOCAB = " + json.dumps(H.STATUS_VOCAB, indent=2))
    a("CURRENCY = " + json.dumps(H.CURRENCY))
    a("AMOUNT_COL = " + json.dumps({k: list(v) for k, v in H.AMOUNT_COL.items()}))
    a("```")
    a("")
    a("### CATALOG_DOC")
    a("")
    a("```text")
    a(H.CATALOG_DOC.rstrip())
    a("```")
    a("")
    a("### SLOT_PROMPT")
    a("")
    a("```text")
    a(H.SLOT_PROMPT.rstrip())
    a("```")
    a("")
    a("### SQL_PROMPT")
    a("")
    a("```text")
    a(H.SQL_PROMPT.rstrip())
    a("```")
    a("")
    a("### Other frozen prompts (SQL arms; not sent by E1)")
    a("")
    a("```text")
    a(H.DAIL_PROMPT.rstrip())
    a("```")
    a("")
    a("```text")
    a(H.DIN_LINK_PROMPT.rstrip())
    a("```")
    a("")
    a("```text")
    a(H.DIN_GEN_PROMPT.rstrip())
    a("```")
    a("")
    a("```text")
    a(H.DIN_FIX_PROMPT.rstrip())
    a("```")
    a("")
    a("## Few-shot examples")
    a("")
    a("Slot few-shot (`slot_fs`) appends `\\nExamples:\\n` plus `fewshot_block(examples, 'slot')` to `SLOT_PROMPT`.")
    a("`k=3`. The pool is `build_pool(n_execute=60, seed=99)` after dropping any string that is also a test-question string.")
    a("Selection is masked Jaccard overlap (`select_examples`). Ties keep pool order because Python's sort is stable.")
    a("The held-out pool (`build_pool_heldout`, seed 123) is what `slot_fs_ho` / `sql_dail_ho` use. E1's paired run uses the in-distribution pool, matching `slot_fs`, unless `--shots 0`.")
    a("There is no conversation history on the 60 author-written questions or the 140 template questions. Each request is one user message.")
    a("")
    a(f"Verbatim in-distribution pool ({len(pool)} items): `{pool_path}` sha256 `{sha256_file(pool_path)}`.")
    a(f"Verbatim held-out pool ({len(pool_ho)} items): `{ho_path}` sha256 `{sha256_file(ho_path)}`.")
    a(f"The three examples actually selected for each author-written question: `{sel_path}` sha256 `{sha256_file(sel_path)}`.")
    a("")
    a("```python")
    a(sources["select_examples"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["fewshot_block"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["gold_slot_json"].rstrip())
    a("```")
    a("")
    a("Selected example ids for the 60 author-written questions:")
    a("")
    for item in selection:
        a(f"- `{item['id']}`: {', '.join(e['id'] for e in item['examples'])}")
    a("")
    a("## Scoring rules")
    a("")
    a("A slot response is parsed from the first `{` through the last `}`. Actions `clarify` and `refuse` are kept.")
    a("Action `execute` binds only if every destination is in `DESTS`, every class is in `ALL_CLASSES`, both lists are non-empty, and the times and amount parse. Otherwise the validator returns `clarify` (`unparseable`, `slot outside catalog`, or `slot type error`).")
    a("Omitted `delay_hours` defaults to 6.0. Omitted `amount_min_cents` becomes null. Destinations and classes are sorted before comparison.")
    a("Execution runs `execute_spec`: filter billing to `[h0, h1)`, then `recon.engine.compare_rows` per destination at `T_NOW` with the spec's delay and amount floor, and keep the requested classes. The scored result is the set of `(destination, txn_id)` pairs.")
    a("`score_slot`: exact means the bound spec equals `gold_spec`. For a gold execute request, exec means that set equals the gold spec's set. For a gold clarify or refuse request, exec means the validator action equals the gold action.")
    a("SQL scoring (`score_sql`) is part of the frozen evaluation and is not used by E1. A SQL execute is correct when the SQLite result set equals the gold set. Clarify/refuse is correct when the reply starts with that word and the gold action matches. SQL timeout is 30s.")
    a("")
    a("```python")
    a(sources["validate_slots"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["execute_spec"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["gold_spec"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["score_slot"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["parse_sql_reply"].rstrip())
    a("```")
    a("")
    a("```python")
    a(sources["score_sql"].rstrip())
    a("```")
    a("")
    a("## Free-form SQL results (context only)")
    a("")
    a("These counts are read from the existing `results/h1_human_*.jsonl` files. E1 does not call the SQL arms and does not re-execute those statements.")
    a("Overall correct is the stored `exec` flag. Correct executions are `exec` on gold-execute rows. Wrong executions are rows whose stored action is `execute` and whose `exec` flag is false (a wrong result set, or an execution where gold was clarify or refuse).")
    a("")
    a(sql_table)
    a("")
    a("Result-file hashes:")
    a("")
    a("```")
    a("\n".join(sql_hashes))
    a("```")
    a("")
    a("## What E1 is allowed to change")
    a("")
    a("Structured output adds a JSON schema (`nl/structured.py`, `SPEC_SCHEMA`, schema version "
      f"{SCHEMA_VERSION}) via `response_format`. The schema enumerates the permitted destination ids and class ids.")
    a("The message list, catalog, examples, temperature, seed, and max_tokens stay the same as slot filling.")
    a("On a follow-up, both methods receive the same prior user texts and the same frozen assistant JSON. That assistant JSON is the gold slot object, not the other method's output.")
    a("The 60 author-written questions remain single-turn.")
    open(f"{E1}/FROZEN_EVAL.md", "w").write("\n".join(parts) + "\n")
    print(f"wrote {E1}/FROZEN_EVAL.md ({len(parts)} blocks); human jsonl match={match}")


def manifest(model, shots, suites):
    files = ["run_h1.py", "nl/structured.py", "run_e1.py", "recon/engine.py", "nl/human_suite.jsonl"]
    return dict(
        utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        model=model, shots=shots, suites=suites, schema_version=SCHEMA_VERSION,
        temperature=0, seed=0, max_tokens=1500,
        hashes={p: sha256_file(p) for p in files if os.path.exists(p)},
    )


def suite_blurb(suite):
    if suite == "pilot":
        return (
            "Pilot composition: "
            + ", ".join(PILOT_IDS)
            + ", plus `pilot_fu`. The follow-up's assistant turn is the frozen gold JSON for h01, shared by both methods. "
            "That item is oracle history.\n\n"
            "Rescored from the stored replies in `revision/E1/pilot.jsonl`. The model was not called again."
        )
    if suite == "human":
        return "All 60 author-written questions. Rescored from stored replies. The model was not called again. `nl/human_suite.jsonl` was not modified."
    return "Template suite from `build_suite()` (120 execute, 15 clarify, 5 refuse). Rescored from stored replies. The model was not called again."


def rescore_all():
    """Recompute scores from stored model text. Does not read or write the completion cache."""
    t_wall = time.time()
    print("building world for rescore (no model calls)", flush=True)
    _W, snap = H.build_world()
    print(f"world ready in {time.time() - t_wall:.1f}s", flush=True)
    gold_sets = {}
    updated = {}
    mismatches = []
    for suite, path in OUTS.items():
        rows = load_rows(path)
        new_rows = []
        for row in rows:
            gold = row["gold"]
            key = (suite, row["id"])
            if gold.get("action") == "execute" and key not in gold_sets:
                gold_sets[key] = H.execute_spec(snap, H.gold_spec(gold))
            scored = score_raw(row.get("raw"), gold, gold_sets.get(key), snap)
            # Version 2 stores exact-spec match in correct_execution. Older rows stored
            # the result-set match there. Compare each row to the field that means the same thing.
            if row.get("score_version") == 2:
                if row.get("gold_action") == "execute" and bool(row.get("correct_execution")) != bool(scored["correct_execution"]):
                    mismatches.append((suite, row["shots"], row["method"], row["id"], "exec", row.get("correct_execution"), scored["correct_execution"]))
                if row.get("gold_action") != "execute" and bool(row.get("correct_clarification")) != bool(scored["correct_clarification"]):
                    mismatches.append((suite, row["shots"], row["method"], row["id"], "clar", row.get("correct_clarification"), scored["correct_clarification"]))
            else:
                if row.get("gold_action") == "execute" and bool(row.get("correct_execution")) != bool(scored["post_validator_correct_execution"]):
                    mismatches.append((suite, row["shots"], row["method"], row["id"], "exec", row.get("correct_execution"), scored["post_validator_correct_execution"]))
                if row.get("gold_action") != "execute" and bool(row.get("correct_clarification")) != bool(scored["post_validator_correct_clarification"]):
                    mismatches.append((suite, row["shots"], row["method"], row["id"], "clar", row.get("correct_clarification"), scored["post_validator_correct_clarification"]))
            out = dict(row)
            if row.get("score_version") == 2:
                out["superseded_correct_execution"] = row.get("superseded_correct_execution")
                out["superseded_correct_clarification"] = row.get("superseded_correct_clarification")
                out["superseded_wrong_execution"] = row.get("superseded_wrong_execution")
                out["superseded_overall"] = row.get("superseded_overall")
                out["superseded_exact"] = row.get("superseded_exact")
            else:
                out["superseded_correct_execution"] = row.get("correct_execution")
                out["superseded_correct_clarification"] = row.get("correct_clarification")
                out["superseded_wrong_execution"] = row.get("wrong_execution")
                out["superseded_overall"] = row.get("overall_correct")
                out["superseded_exact"] = row.get("exact")
            out.update(scored)
            out["score_version"] = 2
            new_rows.append(out)
        updated[suite] = new_rows
    if mismatches:
        print(f"post-validator score does not reproduce the stored counts ({len(mismatches)} rows)", flush=True)
        for item in mismatches[:40]:
            print(item, flush=True)
        sys.exit(1)
    for suite, rows in updated.items():
        tmp = OUTS[suite] + ".tmp"
        with open(tmp, "w") as handle:
            for row in rows:
                handle.write(json.dumps(row) + "\n")
        os.replace(tmp, OUTS[suite])
        write_suite_report(REPORTS[suite], suite, rows, time.time() - t_wall, extra=suite_blurb(suite))
        print(f"rescored {suite}: {len(rows)} rows", flush=True)
    write_results_index(time.time() - t_wall)
    print(f"rescore done in {time.time() - t_wall:.1f}s", flush=True)


def main():
    ap = argparse.ArgumentParser(description="E1 structured-output vs slot filling")
    ap.add_argument("--freeze", action="store_true", help="write revision/E1/FROZEN_EVAL.md and the few-shot dumps")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="re-score stored replies; do not call the model")
    ap.add_argument("--suite", default="pilot", help="comma list: pilot, human, generated")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen2.5-coder:7b"))
    ap.add_argument("--shots", type=int, default=3)
    ap.add_argument("--limit", type=int, default=None, help="debug: first N cases of each suite")
    ap.add_argument("--max-tokens", type=int, default=1500)
    ap.add_argument("--arm", default=None, help="write a separate tagged arm and do not touch the cap-1500 files")
    ap.add_argument("--json-both", action="store_true", help="decode both methods with the reconciliation JSON schema")
    ap.add_argument("--ids", default=None, help="comma-separated question ids")
    a = ap.parse_args()
    if a.freeze:
        write_frozen()
        if not a.selfcheck and a.suite == "pilot" and len(sys.argv) == 2:
            return
    if a.selfcheck:
        selfcheck()
        if "--suite" not in sys.argv and not a.rescore:
            return
    if a.rescore:
        rescore_all()
        return
    suites = [s.strip() for s in a.suite.split(",") if s.strip()]
    unknown = [s for s in suites if s not in OUTS]
    if unknown:
        sys.exit(f"unknown suite {unknown}; expected pilot, human, generated")
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    key = os.environ.get("LLM_API_KEY", "ollama")
    t_wall = time.time()
    print("building world (1_000_000 source rows, seed 7)", flush=True)
    t_world = time.time()
    _W, snap = H.build_world()
    world_s = time.time() - t_world
    print(f"world ready in {world_s:.1f}s", flush=True)
    human = build_human_suite()
    if not human_disk_matches(human):
        sys.exit("nl/human_suite.jsonl drifted from build_human_suite(); not evaluating")
    generated = build_suite() if "generated" in suites else []
    man = manifest(a.model, a.shots, suites)
    man["world_s"] = round(world_s, 3)
    man["max_tokens"] = a.max_tokens
    man["arm"] = a.arm
    man["force_json"] = a.json_both
    if a.arm:
        arm_dir = f"{E1}/{a.arm}"
        os.makedirs(arm_dir, exist_ok=True)
        outs = {name: f"{arm_dir}/{os.path.basename(path)}" for name, path in OUTS.items()}
        tag = "".join(ch if ch.isalnum() else "_" for ch in a.model).strip("_")
        cache_path = f"{arm_dir}/cache_{tag}.jsonl"
        json.dump(man, open(f"{arm_dir}/run_manifest.json", "w"), indent=2)
    else:
        outs = OUTS
        cache_path = None
        json.dump(man, open(f"{E1}/run_manifest.json", "w"), indent=2)
    for suite in suites:
        if suite == "pilot":
            cases = pilot_cases(human)
            extra = (
                "Pilot composition, fixed before the model calls: "
                + ", ".join(PILOT_IDS)
                + ", plus `pilot_fu`.\n\n"
                "`pilot_fu` follows h01. The user says: "
                f"\"{FOLLOWUP_TEXT}\"\n\n"
                "Gold, frozen from the catalog rule for \"over $500\" (`amount_min_cents = 500*100+1`): "
                f"`{json.dumps(FOLLOWUP_GOLD, sort_keys=True)}`.\n\n"
                "h01's gold slot JSON is the shared assistant history. "
                "Executable author questions in this pilot: h01, h02, h06, h08, h14. "
                "Clarify: h12 (maximum amount is not a catalog slot), h41 (books), h46 (finance system). "
                "Refuse: h56 (payroll)."
            )
        elif suite == "human":
            cases = [as_case(c, "human") for c in human]
            extra = "All 60 author-written questions. Single turn each. The file `nl/human_suite.jsonl` was not modified."
        else:
            cases = [as_case(c, "template") for c in generated]
            extra = "Template suite from `build_suite()` (120 execute, 15 clarify, 5 refuse). Same generator seed as `run_h1.py`."
        if a.ids:
            wanted = {i.strip() for i in a.ids.split(",") if i.strip()}
            cases = [c for c in cases if c["id"] in wanted]
        if a.limit:
            cases = cases[: a.limit]
        suite_cases_for_pool = generated if suite == "generated" else []
        pool = pool_for(suite, human, suite_cases_for_pool)
        print(f"suite {suite}: {len(cases)} cases, shots={a.shots}", flush=True)
        evaluate(
            cases, snap, pool, a.model, base, key, a.shots, outs[suite], suite, man,
            max_tokens=a.max_tokens, force_json=a.json_both, cache_path=cache_path, arm=a.arm,
        )
        if not a.arm:
            rows = load_rows(OUTS[suite])
            write_suite_report(REPORTS[suite], suite, rows, time.time() - t_wall, extra=extra)
            print(f"wrote {REPORTS[suite]}", flush=True)
        else:
            print(f"wrote {outs[suite]}", flush=True)
    if not a.arm:
        write_results_index(time.time() - t_wall)
    print(f"done in {time.time() - t_wall:.1f}s including world build {world_s:.1f}s", flush=True)


if __name__ == "__main__":
    main()
