"""The study ingestion command refuses undersized or non-dry synthetic input."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from revision.E3_kit.ingest_study import gate, study_counts  # noqa: E402


def _conv(writer, cid, text, action="clarify"):
    gold = {"action": action, "reason": "synthetic unbound"}
    if action == "execute":
        gold = {
            "action": "execute", "dests": ["ledger"], "h0": 0, "h1": 24,
            "amount_min_cents": None, "classes": ["missing"], "delay_hours": 6,
        }
    if action == "refuse":
        gold = {"action": "refuse", "reason": "synthetic forbidden"}
    return {
        "writer_id": writer, "conversation_id": cid, "synthetic": True,
        "turns": [
            {"turn": 1, "text": text, "gold": gold},
            {"turn": 2, "text": text + " follow-up", "gold": {"action": "clarify", "reason": "synthetic unbound"}},
        ],
    }


class GateTests(unittest.TestCase):
    def test_refuses_too_few_writers_conversations_and_double_labels(self):
        rows = [_conv("a", f"c{i}", f"utterance {i}") for i in range(5)]
        reasons = gate(study_counts(rows))
        self.assertTrue(any("writers" in r for r in reasons))
        self.assertTrue(any("conversations" in r for r in reasons))
        self.assertTrue(any("double-labelled" in r for r in reasons))

    def test_passes_when_counts_are_met(self):
        rows = []
        for i in range(30):
            rows.append(_conv("a", f"c{i:02d}", f"utterance {i}", "execute" if i % 3 == 0 else "clarify" if i % 3 == 1 else "refuse"))
        for i in range(10):
            rows.append(_conv("b", f"c{i:02d}", f"utterance {i}", "execute" if i % 3 == 0 else "clarify" if i % 3 == 1 else "refuse"))
        for i in range(5):
            rows.append(_conv("c", f"c{i:02d}", f"utterance {i}", "execute" if i % 3 == 0 else "clarify" if i % 3 == 1 else "refuse"))
        self.assertEqual(gate(study_counts(rows)), [])

    def test_text_mismatch_is_not_a_double_label(self):
        first = _conv("a", "c0", "same question", "execute")
        second = _conv("b", "c0", "different question", "execute")
        counts = study_counts([first, second])
        self.assertEqual(counts["double_labelled"], 0)
        self.assertTrue(counts["errors"])


class CommandTests(unittest.TestCase):
    def _write(self, directory, name, rows):
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, name), "w") as handle:
            for row in rows:
                handle.write(json.dumps(row) + "\n")

    def test_command_refuses_a_small_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, "a.jsonl", [_conv("a", "c0", "only one"), _conv("a", "c1", "two")])
            result = subprocess.run(
                [sys.executable, os.path.join(ROOT, "revision/E3_kit/ingest_study.py"), "--dir", tmp, "--dry-run"],
                cwd=ROOT, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Refusing to run", result.stderr + result.stdout)
            self.assertNotIn("No model was called", result.stdout)

    def test_dry_run_writes_marker_and_does_not_claim_a_model_call(self):
        dry = os.path.join(ROOT, "revision/E3_kit/synthetic_dryrun")
        result = subprocess.run(
            [sys.executable, os.path.join(ROOT, "revision/E3_kit/ingest_study.py"), "--dir", dry, "--dry-run"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        marker = os.path.join(ROOT, "revision/E3_kit/SYNTHETIC_DRYRUN_NOT_RESULTS.md")
        self.assertTrue(os.path.exists(marker))
        text = open(marker).read()
        self.assertIn("SYNTHETIC_DRYRUN_NOT_RESULTS", text)
        self.assertIn("No model was called", text)


if __name__ == "__main__":
    unittest.main()
