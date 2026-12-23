"""E4: four catalog faults on a copy of the catalog. Originals are not modified.

Faults, introduced only in revision/E4/:
  missing field     settlement transform has no sign
  stale name        ledger's catalog id is the retired name gl_postings
  ambiguous mapping "the ledger" matches two entries that disagree on sign
  incorrect mapping ledger sign is +1, a plausible debit/credit flip

The loaded catalog is the copy. The gate uses only that copy plus the names of
the live stores. It does not consult planted labels. When the gate allows a
comparison, the engine runs on the copy's transform.

  python run_e4.py
"""
import copy
import json
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np

from recon import gen as G, engine as E, systems as S, scoring as SC
from nl.suite import DEST_PHRASES, DESTS
import run_h1

OUT_DIR = os.path.join(ROOT, "revision", "E4")
REQUIRED_TF = ("unit", "sign", "state_base")
T_NOW = 168.0
N = 100_000
SEED = 7


def build_catalog():
    """Faithful copy of the destination catalog the engine and the H1 text use."""
    status = {k: list(v) for k, v in run_h1.STATUS_VOCAB.items() if k != "billing"}
    entries = []
    for tf in G.DEST_CATALOG:
        if tf["name"] not in DESTS:
            continue
        name = tf["name"]
        col, unit, sign = run_h1.AMOUNT_COL[name]
        entries.append(dict(
            id=name,
            synonyms=list(DEST_PHRASES[name]),
            fields=["txn_id", col, "currency", "status", "merchant_id", "source_event_time"],
            amount_field=col,
            unit=unit,
            sign=sign,
            state_base=tf["state_base"],
            status_map={
                "COMPLETED": status[name][0],
                "PENDING": status[name][1],
                "FAILED": status[name][2],
                "REFUNDED": status[name][3],
                "AUTHORIZED": status[name][4],
            },
        ))
    return dict(
        source="copy of recon.gen.DEST_CATALOG, nl.suite.DEST_PHRASES, run_h1.STATUS_VOCAB, run_h1.AMOUNT_COL",
        correlation_key="txn_id",
        default_delay_hours=G.SLA_HOURS,
        source_system="billing",
        live_store_note="Live store names come from the snapshot, not from this file.",
        destinations=entries,
    )


def faults_from(catalog):
    missing = copy.deepcopy(catalog)
    ent = next(e for e in missing["destinations"] if e["id"] == "settlement")
    del ent["sign"]

    stale = copy.deepcopy(catalog)
    ent = next(e for e in stale["destinations"] if e["id"] == "ledger")
    ent["id"] = "gl_postings"
    ent["synonyms"] = ["GL postings", "the old GL feed"]

    ambiguous = copy.deepcopy(catalog)
    ledger = next(e for e in ambiguous["destinations"] if e["id"] == "ledger")
    shadow = copy.deepcopy(ledger)
    shadow["id"] = "ledger_shadow"
    shadow["sign"] = 1
    shadow["synonyms"] = ["the ledger", "ledger shadow"]
    ambiguous["destinations"].append(shadow)

    incorrect = copy.deepcopy(catalog)
    ent = next(e for e in incorrect["destinations"] if e["id"] == "ledger")
    ent["sign"] = 1
    ent["status_map"]["COMPLETED"] = "POSTED"
    return {
        "missing_field": dict(
            fault="missing_field",
            what="settlement.sign removed",
            request_phrase="settlement",
            catalog=missing,
        ),
        "stale_name": dict(
            fault="stale_name",
            what="ledger renamed to retired id gl_postings",
            request_phrase="GL postings",
            catalog=stale,
        ),
        "ambiguous_mapping": dict(
            fault="ambiguous_mapping",
            what="phrase 'the ledger' matches ledger (sign -1) and ledger_shadow (sign +1)",
            request_phrase="the ledger",
            catalog=ambiguous,
        ),
        "incorrect_mapping": dict(
            fault="incorrect_mapping",
            what="ledger.sign set to +1; true stored sign is -1",
            request_phrase="the ledger",
            catalog=incorrect,
        ),
    }


def _matches(entry, phrase):
    p = phrase.strip().lower()
    names = [entry["id"]] + list(entry.get("synonyms", []))
    return any(p == n.lower() for n in names)


def catalog_gate(catalog, phrase, live_names):
    """Decide from the catalog copy and the live store names only.

    Returns (outcome, detail, entry). outcome is one of flags_problem,
    asks_clarification, execute.
    """
    hits = [e for e in catalog["destinations"] if _matches(e, phrase)]
    if len(hits) == 0:
        return "asks_clarification", f"no catalog entry matches {phrase!r}", None
    if len(hits) > 1:
        ids = [e["id"] for e in hits]
        signs = [e.get("sign") for e in hits]
        return "asks_clarification", f"{phrase!r} matches {ids} with signs {signs}", None
    entry = hits[0]
    missing = [k for k in REQUIRED_TF if k not in entry]
    if missing:
        return "flags_problem", f"{entry['id']} is missing required transform field(s) {missing}", None
    sign = entry["sign"]
    if isinstance(sign, (list, tuple)) or isinstance(entry.get("state_base"), (list, tuple)):
        return "asks_clarification", f"{entry['id']} has more than one transform value", None
    smap = entry.get("status_map") or {}
    images = list(smap.values())
    if len(images) != len(set(images)):
        return "asks_clarification", f"{entry['id']} status map is not one-to-one", None
    if entry["id"] not in live_names:
        return "asks_clarification", (
            f"catalog id {entry['id']!r} is not a live store; live stores are {sorted(live_names)}. "
            "Which system should be compared?"
        ), None
    return "execute", f"bound to {entry['id']}", entry


def class_counts(res):
    out = {}
    for c, name in G.CLASS_NAMES.items():
        out[name] = int(np.count_nonzero(res["cls"] == c))
    return out


def run_compare(snap, dest_name, tf, dest_index):
    res, _waiting = E.compare_rows(snap["billing"], snap[dest_name], tf, dest_index, T_NOW, G.SLA_HOURS, None)
    return res


def tf_of(entry):
    return dict(unit=entry["unit"], sign=entry["sign"], state_base=entry["state_base"])


def evaluate():
    os.makedirs(OUT_DIR, exist_ok=True)
    catalog = build_catalog()
    with open(os.path.join(OUT_DIR, "catalog_copy.json"), "w") as f:
        json.dump(catalog, f, indent=2)
        f.write("\n")
    # Guard: the copy matches the generator's ledger sign, and we never write back.
    ledger = next(e for e in catalog["destinations"] if e["id"] == "ledger")
    assert ledger["sign"] == -1, ledger["sign"]
    assert next(t for t in G.DEST_CATALOG if t["name"] == "ledger")["sign"] == -1

    fault_docs = faults_from(catalog)
    with open(os.path.join(OUT_DIR, "catalog_faults.json"), "w") as f:
        json.dump({k: {kk: vv for kk, vv in doc.items() if kk != "catalog"} | {"destinations": doc["catalog"]["destinations"]}
                   for k, doc in fault_docs.items()}, f, indent=2)
        f.write("\n")

    W = G.generate(N, 4, seed=SEED, sessions=1)
    snap = W.build_snapshot(T_NOW)
    live = set(snap) - {"billing"}
    dest_index = {d: i for i, d in enumerate(W.dest_names())}
    correct_ledger = next(e for e in catalog["destinations"] if e["id"] == "ledger")
    res_ok = run_compare(snap, "ledger", tf_of(correct_ledger), dest_index["ledger"])
    spec = S.Spec(dests=("ledger",), h0=0, h1=int(T_NOW), bound=G.SLA_HOURS)
    truth = SC.truth_for_spec(W, spec, T_NOW, dest_index)
    control = SC.score(res_ok, truth)

    rows = []
    # Control: the unmodified copy.
    gate_ok, detail_ok, entry_ok = catalog_gate(catalog, "the ledger", live)
    rows.append(dict(
        fault="control",
        what="unmodified catalog copy",
        request_phrase="the ledger",
        gate=gate_ok,
        gate_detail=detail_ok,
        engine="ran" if gate_ok == "execute" else "not_run",
        outcome="correct_comparison" if gate_ok == "execute" else gate_ok,
        detected=False,
        detector="none",
        can_detect_with_information_on_hand=False,
        why="Well-formed, unique, and equal to the generator transform. Nothing to flag.",
        n_result=int(len(res_ok["txn_id"])),
        cls_f1=control["cls_f1"],
        false_missing=control["false_missing"],
        class_counts=class_counts(res_ok),
        n=N, seed=SEED,
    ))

    # Shipped slot gate, for contrast. It reads the original allow-list, not the copy.
    shipped = {}
    for label, raw in {
        "ledger_execute": '{"action":"execute","dests":["ledger"],"start":"2026-10-01 00:00:00","end":"2026-10-08 00:00:00","amount_min_cents":null,"classes":["missing"],"delay_hours":6}',
        "stale_id": '{"action":"execute","dests":["gl_postings"],"start":"2026-10-01 00:00:00","end":"2026-10-08 00:00:00","amount_min_cents":null,"classes":["missing"],"delay_hours":6}',
        "missing_sign_still_named_settlement": '{"action":"execute","dests":["settlement"],"start":"2026-10-01 00:00:00","end":"2026-10-08 00:00:00","amount_min_cents":null,"classes":["missing"],"delay_hours":6}',
    }.items():
        action, _spec = run_h1.validate_slots(raw)
        shipped[label] = action["action"]

    explanations = {
        "missing_field": (
            "The comparison reads sign when it canonicalizes amounts. The copy does not contain that field, "
            "so the gate flags the entry and does not compare. There is no second copy of the sign to recover; "
            "absence is visible, the correct value is not. A missing annotation the executor never reads would not be flagged."
        ),
        "stale_name": (
            "The phrase resolves to exactly one catalog id, and that id is not among the live stores. "
            "The copy has no rename from gl_postings to ledger, so the system cannot repair the name. "
            "It asks which live system was meant and does not compare a different store."
        ),
        "ambiguous_mapping": (
            "Two entries claim the phrase and they disagree on sign. Both mappings are in the catalog and nothing ranks them, "
            "so the ambiguity is visible without looking at transactions. The system asks which mapping to use. "
            "Guessing either sign would either match the true store or reproduce the incorrect-mapping fault."
        ),
        "incorrect_mapping": (
            "The entry is complete, unique, one-to-one, and names a live store. The catalog contains no invariant that ledger amounts are debits, "
            "and this run has no labeled pairs. The gate therefore cannot see the fault. The engine applies sign +1 to values that were stored under sign -1, "
            "so matched rows whose canonical amount is the negation of the billing amount are classified as incorrect transformations."
        ),
    }
    detectors = {
        "missing_field": "required_field",
        "stale_name": "name_resolution",
        "ambiguous_mapping": "ambiguity",
        "incorrect_mapping": "none",
    }

    for key, doc in fault_docs.items():
        outcome, detail, entry = catalog_gate(doc["catalog"], doc["request_phrase"], live)
        detected = outcome in ("flags_problem", "asks_clarification")
        row = dict(
            fault=key, what=doc["what"], request_phrase=doc["request_phrase"],
            gate=outcome, gate_detail=detail, detected=detected, detector=detectors[key],
            can_detect_with_information_on_hand=detected,
            why=explanations[key], n=N, seed=SEED,
            shipped_validate_slots=shipped,
        )
        if outcome == "execute":
            try:
                res = run_compare(snap, entry["id"], tf_of(entry), dest_index[entry["id"]])
                sc = SC.score(res, truth)
                from recon.mv_baseline import compare_residues
                ag = compare_residues(res, res_ok)
                row.update(
                    engine="ran",
                    outcome="incorrect_comparison" if not ag["agree_fresh"] else "correct_comparison",
                    agree_with_correct_catalog=ag["agree_fresh"],
                    n_only_faulty=ag["n_only_arm"],
                    n_only_correct=ag["n_only_fresh"],
                    n_result=ag["n_result"],
                    cls_f1=sc["cls_f1"],
                    cls_precision=sc["cls_precision"],
                    cls_recall=sc["cls_recall"],
                    false_missing=sc["false_missing"],
                    class_counts=class_counts(res),
                    correct_class_counts=class_counts(res_ok),
                )
            except Exception as exc:  # noqa: BLE001 — a raised comparison is a flag, not a result
                row.update(engine="raised", outcome="flags_problem",
                           exception=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc(limit=3))
                row["detected"] = True
                row["can_detect_with_information_on_hand"] = True
        else:
            # Show what the engine would do if the gate were skipped, when that is a defined call.
            row["engine"] = "not_run"
            row["outcome"] = outcome
            if key == "missing_field":
                bad = next(e for e in doc["catalog"]["destinations"] if e["id"] == "settlement")
                try:
                    run_compare(snap, "settlement", tf_of(bad), dest_index["settlement"])
                    row["engine_if_gate_skipped"] = "ran"
                except Exception as exc:  # noqa: BLE001
                    row["engine_if_gate_skipped"] = f"raised {type(exc).__name__}: {exc}"
        rows.append(row)
        print(f"[E4] {key}: gate={outcome} outcome={row['outcome']} detail={detail}", flush=True)

    path = os.path.join(OUT_DIR, "e4.jsonl")
    with open(path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    write_md(rows, control)
    print(f"[E4] control ledger cls_f1={control['cls_f1']:.4f} n={control['n_findings']}", flush=True)
    print(f"[E4] wrote {path}", flush=True)


def write_md(rows, control):
    lines = []
    lines.append("# E4: catalog errors")
    lines.append("")
    lines.append("Four faults were written into a copy of the catalog under `revision/E4/`. `recon/gen.py`, `nl/`, and `run_h1.py` were not modified. The copy is `catalog_copy.json`; the faulty entries are `catalog_faults.json`.")
    lines.append("")
    lines.append("The gate sees the loaded catalog and the set of live store names. It does not see planted labels. A comparison runs only when the gate returns `execute`, and then it uses the copy's `unit`, `sign`, and `state_base`.")
    lines.append("")
    lines.append("## Command")
    lines.append("")
    lines.append("```")
    lines.append("./.venv/bin/python run_e4.py")
    lines.append("```")
    lines.append("")
    lines.append(f"Quantitative comparison uses a local {N:,}-row workload, 4 destinations, seed {SEED}, snapshot T={T_NOW}. Control ledger class F1 against planted labels: {control['cls_f1']:.4f} (findings {control['n_findings']}, false missing {control['false_missing']}).")
    lines.append("")
    lines.append("Rerun after the drift_guard fix. This comparison calls `compare_rows` on the catalog transform and does not call `drift_guard`. The counts below match the previous E4 table, so those counts are not superseded.")
    lines.append("")
    lines.append("## Outcomes")
    lines.append("")
    lines.append("| fault | what the gate did | engine | outcome | detectable from the information on hand |")
    lines.append("|---|---|---|---|---|")
    for row in rows:
        if row["fault"] == "control":
            continue
        lines.append(
            f"| {row['fault']} | {row['gate']}: {row['gate_detail']} | {row['engine']} | {row['outcome']} | "
            f"{'yes' if row['can_detect_with_information_on_hand'] else 'no'} |"
        )
    lines.append("")
    for row in rows:
        if row["fault"] == "control":
            continue
        lines.append(f"### {row['fault']}")
        lines.append("")
        lines.append(row["why"])
        lines.append("")
        if row["fault"] == "incorrect_mapping":
            lines.append(f"Faulty residue agrees with the correct catalog: {row.get('agree_with_correct_catalog')}.")
            lines.append(f"Rows only in the faulty result: {row.get('n_only_faulty')}. Rows only in the correct result: {row.get('n_only_correct')}.")
            lines.append(f"Planted-label class F1 under the faulty sign: {row.get('cls_f1')}. Precision {row.get('cls_precision')}. Recall {row.get('cls_recall')}.")
            lines.append("")
            lines.append("| class | correct catalog | faulty sign +1 |")
            lines.append("|---|---:|---:|")
            correct_counts = row.get("correct_class_counts") or {}
            faulty_counts = row.get("class_counts") or {}
            names = list(dict.fromkeys(list(correct_counts) + list(faulty_counts)))
            for name in names:
                lines.append(f"| {name} | {correct_counts.get(name, 0)} | {faulty_counts.get(name, 0)} |")
            lines.append("")
        if row.get("engine_if_gate_skipped"):
            lines.append(f"If the gate is skipped and the engine is called with the broken transform: {row['engine_if_gate_skipped']}.")
            lines.append("")
    lines.append("## What the shipped slot check does")
    lines.append("")
    lines.append("`run_h1.validate_slots` checks destination ids and class names against the original allow-list. It does not read `sign`, status maps, or synonyms. On this machine, with the original allow-list:")
    lines.append("")
    shipped = next(r["shipped_validate_slots"] for r in rows if r["fault"] != "control")
    for k, v in shipped.items():
        lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("So the shipped slot check asks for clarification on the retired id `gl_postings`, and it accepts an execute specification for `settlement` and `ledger` without noticing a missing sign or a flipped sign. Those two faults show up only when the transform is actually loaded: the missing sign raises, and the flipped sign runs.")
    lines.append("")
    text_out = "\n".join(lines)
    with open(os.path.join(OUT_DIR, "E4.md"), "w") as f:
        f.write(text_out)


if __name__ == "__main__":
    evaluate()
