"""Negative cases for the seed-7 pilot gate. No cluster."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e8_require_pilot import evaluate  # noqa: E402
from spark_recon import E2_ARMS, E2_TURNS  # noqa: E402

CODE = "abc123"
RUN = "e8_pilot"


def row(arm, turn, **over):
    session = 0 if turn in E2_TURNS[:4] else 1
    base = {
        "run_id": RUN, "system": arm, "turn": turn, "session": session,
        "agree_fresh": True, "executors": 4, "seed": 7, "workload": "large",
        "n": 10_000_000, "n_dests": 4,
        "observed_executor_hosts": "e8-w1,e8-w2,e8-w3,e8-w4",
        "os_page_cache": "e8-m=dropped e8-w1=dropped e8-w2=dropped e8-w3=dropped e8-w4=dropped",
    }
    base.update(over)
    return base


def write_pair(directory, rows, completion_over=None, jsonl_name=None):
    body = "".join(json.dumps(r) + "\n" for r in rows)
    name = jsonl_name or f"e8_{RUN}_seed7.jsonl"
    jsonl = os.path.join(directory, name)
    with open(jsonl, "w", encoding="utf-8") as handle:
        handle.write(body)
    import hashlib
    digest = hashlib.sha256(body.encode()).hexdigest()
    doc = {
        "run_id": RUN, "status": "PASSED", "seed": 7, "promote_next_seeds": True,
        "rows": 42, "unique_rows": 42,
        "jsonl": f"/mnt/data/results/{RUN}/{name}",
        "jsonl_sha256": digest,
        "code_sha256": CODE,
        "benchmark": {
            "n": 10_000_000, "n_dests": 4, "workload": "large", "sessions": 2,
            "e2_script": True, "executors": 4, "systems": list(E2_ARMS), "cdc": "kafka",
        },
    }
    if completion_over:
        for key, value in completion_over.items():
            if key == "benchmark":
                doc["benchmark"].update(value)
            else:
                doc[key] = value
    comp = os.path.join(directory, f"e8_{RUN}_seed7.completion.json")
    with open(comp, "w", encoding="utf-8") as handle:
        json.dump(doc, handle)
    return comp


def full_rows():
    return [row(arm, turn) for arm in E2_ARMS for turn in E2_TURNS]


def expect_ok(label, comp):
    problems = evaluate(comp, RUN, code_hash=CODE, workload="large", n=10_000_000, n_dests=4)
    if problems:
        raise SystemExit(f"{label} expected OK, got {problems}")
    print("PASS", label)


def expect_reject(label, comp, needle):
    problems = evaluate(comp, RUN, code_hash=CODE, workload="large", n=10_000_000, n_dests=4)
    text = "; ".join(problems)
    if not problems or needle not in text:
        raise SystemExit(f"{label} expected {needle!r} in {text!r}")
    print("PASS", label)


def main():
    with tempfile.TemporaryDirectory() as td:
        comp = write_pair(td, full_rows())
        expect_ok("sibling jsonl ignores the VM path", comp)

        claimed = "/mnt/data/results/only-on-the-vm.jsonl"
        # The checker must not open that path. Point the completion at it
        # while the sibling file is the real one. Already the case above.
        with open(comp, encoding="utf-8") as handle:
            doc = json.load(handle)
        if not str(doc["jsonl"]).startswith("/mnt/data/"):
            raise SystemExit("fixture did not keep a VM path")
        if os.path.isfile(claimed):
            raise SystemExit("VM path exists on this machine; the test is invalid")

        empty = os.path.join(td, "empty")
        os.makedirs(empty)
        comp = write_pair(empty, [])
        # one empty line, completion still claims 42
        jsonl = os.path.join(empty, f"e8_{RUN}_seed7.jsonl")
        with open(jsonl, "w", encoding="utf-8") as handle:
            handle.write("\n")
        import hashlib
        digest = hashlib.sha256(b"\n").hexdigest()
        with open(comp, encoding="utf-8") as handle:
            doc = json.load(handle)
        doc["jsonl_sha256"] = digest
        doc["rows"] = 42
        with open(comp, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        expect_reject("one empty jsonl line is not 42 rows", comp, "jsonl rows")

        bad_exec = os.path.join(td, "exec2")
        os.makedirs(bad_exec)
        comp = write_pair(bad_exec, full_rows(), completion_over={
            "benchmark": {
                "n": 10_000_000, "workload": "large", "sessions": 2,
                "e2_script": True, "executors": 2, "systems": list(E2_ARMS),
            },
        })
        expect_reject("two executors are not four workers", comp, "executors 2")

        bad_agree = os.path.join(td, "agree")
        os.makedirs(bad_agree)
        rows = full_rows()
        rows[0] = row(rows[0]["system"], rows[0]["turn"], agree_fresh=False)
        comp = write_pair(bad_agree, rows)
        expect_reject("a false agreement fails the gate", comp, "agree_fresh")

        bad_id = os.path.join(td, "runid")
        os.makedirs(bad_id)
        rows = full_rows()
        rows[3] = row(rows[3]["system"], rows[3]["turn"], run_id="other")
        comp = write_pair(bad_id, rows)
        expect_reject("a row run_id must match", comp, "run_id")

        for label, values, reason in [
            ("wrong_session", {"session": 2}, "coverage"),
            ("workers_unobserved", {"observed_executor_hosts": ""}, "observed Spark workers"),
            ("cache_drop_failed", {"os_page_cache": "e8-m=drop_failed"}, "cache drops"),
            ("wrong_seed", {"seed": 8}, "row seed"),
        ]:
            directory = os.path.join(td, label)
            os.makedirs(directory)
            rows = full_rows()
            rows[0] = row(rows[0]["system"], rows[0]["turn"], **values)
            expect_reject(label, write_pair(directory, rows), reason)

    print("PILOT_TESTS_OK")


if __name__ == "__main__":
    main()
