"""Check conversation labels against the reconciliation catalog.

Accepts JSONL (one conversation per line) or CSV (one turn per row).
Does not call a model. Exits 1 when any error is found.

    .venv/bin/python revision/E3_kit/validate_labels.py --questions revision/E3_kit/smoke_conversations.jsonl --allow-synthetic
    .venv/bin/python revision/E3_kit/validate_labels.py --compare writer_a.jsonl writer_b.jsonl --allow-synthetic
"""
import argparse
import csv
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from nl.suite import ALL_CLASSES, DESTS  # noqa: E402

ACTIONS = ("execute", "clarify", "refuse")
SNAPSHOT_END = 168.0
PLACEHOLDER = "REPLACE_"


def _blank(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.replace("|", ";").split(";") if part.strip()]
    return [str(value).strip()]


def _number(value, field, errors, where):
    if isinstance(value, bool) or _blank(value):
        errors.append(f"{where}: {field} must be a number")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(f"{where}: {field} must be a number")
        return None
    if not math.isfinite(number):
        errors.append(f"{where}: {field} must be finite")
        return None
    return number


def _amount(value, errors, where):
    if _blank(value):
        return None
    if isinstance(value, bool):
        errors.append(f"{where}: amount_min_cents must be an integer or empty")
        return None
    try:
        if isinstance(value, str) and "." in value:
            raise ValueError
        number = int(value)
    except (TypeError, ValueError):
        errors.append(f"{where}: amount_min_cents must be an integer or empty")
        return None
    if number < 0:
        errors.append(f"{where}: amount_min_cents must be >= 0")
    return number


def check_turn(turn, where, errors, warnings):
    text = turn.get("text") if isinstance(turn, dict) else None
    if _blank(text) or str(text).startswith(PLACEHOLDER):
        errors.append(f"{where}: text is empty or still a placeholder")
    gold = turn.get("gold") if isinstance(turn, dict) else None
    if not isinstance(gold, dict):
        errors.append(f"{where}: gold object is missing")
        return
    action = gold.get("action")
    if action not in ACTIONS:
        errors.append(f"{where}: gold_action must be execute, clarify, or refuse")
        return
    if action != "execute":
        reason = gold.get("reason") or gold.get("question")
        if _blank(reason) or str(reason).startswith(PLACEHOLDER):
            errors.append(f"{where}: {action} needs a reason")
        if any(not _blank(gold.get(field)) for field in ("dests", "classes", "h0", "h1", "amount_min_cents", "delay_hours")):
            warnings.append(f"{where}: {action} should not also carry an executable specification")
        return
    dests = _as_list(gold.get("dests"))
    classes = _as_list(gold.get("classes"))
    if not dests:
        errors.append(f"{where}: execute needs at least one destination")
    unknown = [d for d in dests if d not in DESTS]
    if unknown:
        errors.append(f"{where}: destinations not in the catalog: {', '.join(unknown)}")
    if len(dests) != len(set(dests)):
        errors.append(f"{where}: duplicate destinations")
    if not classes:
        errors.append(f"{where}: execute needs at least one class")
    bad_classes = [c for c in classes if c not in ALL_CLASSES]
    if bad_classes:
        errors.append(f"{where}: classes not in the catalog: {', '.join(bad_classes)}")
    h0 = _number(gold.get("h0"), "h0", errors, where)
    h1 = _number(gold.get("h1"), "h1", errors, where)
    if h0 is not None and h1 is not None:
        if not (0 <= h0 < h1 <= SNAPSHOT_END):
            errors.append(f"{where}: window must satisfy 0 <= h0 < h1 <= {int(SNAPSHOT_END)}")
    _amount(gold.get("amount_min_cents"), errors, where)
    delay = _number(gold.get("delay_hours"), "delay_hours", errors, where)
    if delay is not None and not (0 < delay <= SNAPSHOT_END):
        errors.append(f"{where}: delay_hours must be > 0 and <= {int(SNAPSHOT_END)}")


def check_conversation(conv, index, errors, warnings, allow_synthetic):
    where = conv.get("conversation_id") or f"line-{index}"
    if str(conv.get("writer_id") or "").startswith(PLACEHOLDER) or _blank(conv.get("writer_id")):
        errors.append(f"{where}: writer_id is empty or still a placeholder")
    if _blank(conv.get("conversation_id")) or str(conv.get("conversation_id")).startswith("REPLACE"):
        errors.append(f"{where}: conversation_id is empty or still a placeholder")
    if conv.get("synthetic") is True and not allow_synthetic:
        errors.append(f"{where}: synthetic conversations are not study data")
    turns = conv.get("turns")
    if not isinstance(turns, list):
        errors.append(f"{where}: turns must be a list")
        return
    if not (2 <= len(turns) <= 5):
        errors.append(f"{where}: a conversation needs 2 to 5 turns, found {len(turns)}")
    for i, turn in enumerate(turns, start=1):
        number = turn.get("turn", i) if isinstance(turn, dict) else i
        if number != i:
            errors.append(f"{where}: turn numbers must be 1..n in order")
        check_turn(turn, f"{where} turn {i}", errors, warnings)


def load_jsonl(path):
    conversations = []
    for line_no, line in enumerate(open(path), start=1):
        if not line.strip():
            continue
        try:
            conversations.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{line_no}: invalid JSON ({exc})")
    return conversations


def load_csv(path):
    with open(path, newline="") as handle:
        rows = list(csv.DictReader(handle))
    grouped = {}
    order = []
    for row in rows:
        cid = (row.get("conversation_id") or "").strip()
        if cid not in grouped:
            grouped[cid] = dict(writer_id=(row.get("writer_id") or "").strip(), conversation_id=cid, synthetic=False, turns=[])
            order.append(cid)
        amount = row.get("amount_min_cents")
        gold = dict(
            action=(row.get("gold_action") or "").strip(),
            dests=_as_list(row.get("dests")),
            h0=row.get("h0"),
            h1=row.get("h1"),
            amount_min_cents=None if _blank(amount) else amount,
            classes=_as_list(row.get("classes")),
            delay_hours=row.get("delay_hours"),
            reason=(row.get("reason") or "").strip(),
        )
        if gold["action"] != "execute":
            gold = {"action": gold["action"], "reason": gold["reason"]}
        grouped[cid]["turns"].append(dict(turn=len(grouped[cid]["turns"]) + 1, text=row.get("text") or "", gold=gold))
    return [grouped[cid] for cid in order]


def load_questions(path):
    if path.endswith(".csv"):
        return load_csv(path)
    return load_jsonl(path)


def validate(conversations, allow_synthetic=False):
    errors, warnings = [], []
    seen = set()
    actions = []
    for i, conv in enumerate(conversations, start=1):
        check_conversation(conv, i, errors, warnings, allow_synthetic)
        cid = conv.get("conversation_id")
        if cid in seen:
            errors.append(f"{cid}: duplicate conversation_id")
        seen.add(cid)
        for turn in conv.get("turns") or []:
            gold = turn.get("gold") if isinstance(turn, dict) else None
            if isinstance(gold, dict) and gold.get("action") in ACTIONS:
                actions.append(gold["action"])
    for action in ACTIONS:
        if action not in actions:
            warnings.append(f"the file has no {action} turn; the study set needs all three kinds")
    return errors, warnings


def _turn_key(conv, turn, index):
    return (str(conv.get("conversation_id")), index, (turn.get("text") or "").strip())


def _pairs(left, right):
    index_r = {}
    for conv in right:
        for i, turn in enumerate(conv.get("turns") or [], start=1):
            index_r[_turn_key(conv, turn, i)] = turn
    pairs = []
    missing = []
    for conv in left:
        for i, turn in enumerate(conv.get("turns") or [], start=1):
            key = _turn_key(conv, turn, i)
            other = index_r.get(key)
            if other is None:
                missing.append(f"{key[0]} turn {i}")
                continue
            pairs.append((turn, other))
    return pairs, missing


def _norm_spec(gold):
    if not isinstance(gold, dict) or gold.get("action") != "execute":
        return None
    amount = gold.get("amount_min_cents")
    try:
        amount_n = None if _blank(amount) else int(amount)
        h0, h1, delay = float(gold["h0"]), float(gold["h1"]), float(gold["delay_hours"])
    except (TypeError, ValueError, KeyError):
        return None
    return (tuple(sorted(_as_list(gold.get("dests")))), h0, h1, amount_n, tuple(sorted(_as_list(gold.get("classes")))), delay)


def cohen_kappa(labels):
    if not labels:
        return None
    n = len(labels)
    cats = sorted({a for a, _b in labels} | {b for _a, b in labels})
    agree = sum(a == b for a, b in labels) / n
    chance = 0.0
    for cat in cats:
        chance += (sum(a == cat for a, _b in labels) / n) * (sum(b == cat for _a, b in labels) / n)
    if chance == 1:
        return 1.0
    return (agree - chance) / (1 - chance)


def compare(left, right):
    pairs, missing = _pairs(left, right)
    actions = []
    for a, b in pairs:
        ga = (a.get("gold") or {}).get("action")
        gb = (b.get("gold") or {}).get("action")
        actions.append((ga, gb))
    both_execute = [(a, b) for a, b in pairs if (a.get("gold") or {}).get("action") == "execute" and (b.get("gold") or {}).get("action") == "execute"]
    spec_match = sum(_norm_spec(a.get("gold")) == _norm_spec(b.get("gold")) and _norm_spec(a.get("gold")) is not None for a, b in both_execute)
    action_agree = sum(a == b for a, b in actions)
    return dict(
        overlapping=len(pairs), missing=missing, action_agree=action_agree,
        kappa=cohen_kappa(actions), execute_overlap=len(both_execute), spec_agree=spec_match,
    )


def main():
    ap = argparse.ArgumentParser(description="Validate reconciliation conversation labels")
    ap.add_argument("--questions", help="JSONL or CSV labels")
    ap.add_argument("--compare", nargs=2, metavar=("FIRST", "SECOND"), help="two files with the same utterances")
    ap.add_argument("--allow-synthetic", action="store_true")
    a = ap.parse_args()
    if a.compare:
        left, right = load_questions(a.compare[0]), load_questions(a.compare[1])
        for name, convs in ((a.compare[0], left), (a.compare[1], right)):
            errors, warnings = validate(convs, allow_synthetic=a.allow_synthetic)
            if errors:
                sys.exit(name + " is not valid catalog labels:\n- " + "\n- ".join(errors))
        stats = compare(left, right)
        n = stats["overlapping"]
        print(f"Overlapping turns: {n}")
        if stats["missing"]:
            print(f"Turns present only in the first file: {len(stats['missing'])}")
        if n:
            print(f"Action agreement: {stats['action_agree']}/{n}")
            print(f"Cohen's kappa (execute/clarify/refuse): {stats['kappa']:.3f}")
        if stats["execute_overlap"]:
            print(f"Exact specification agreement on execute/execute turns: {stats['spec_agree']}/{stats['execute_overlap']}")
        return
    if not a.questions:
        sys.exit("Pass --questions or --compare")
    conversations = load_questions(a.questions)
    errors, warnings = validate(conversations, allow_synthetic=a.allow_synthetic)
    turns = sum(len(c.get("turns") or []) for c in conversations)
    print(f"{a.questions}: {len(conversations)} conversations, {turns} turns")
    for warning in warnings:
        print(f"warning: {warning}")
    if errors:
        print("errors:")
        for error in errors:
            print(f"- {error}")
        sys.exit(1)
    print("labels match the catalog")


if __name__ == "__main__":
    main()
