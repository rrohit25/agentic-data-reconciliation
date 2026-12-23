"""E1 scorer: raw decisions, and exact specs rather than accidental result-set matches."""
import json
import unittest

from nl.structured import score_response


def _run(raw, gold, same_set=None):
    if same_set is None:
        def execute(spec):
            raise AssertionError("validator should not have produced a runnable spec")
        return score_response(raw, gold, execute=execute)
    def execute(_spec):
        return same_set
    return score_response(raw, gold, execute=execute, gold_set=same_set)


class CatalogRewriteTests(unittest.TestCase):
    def test_execute_naming_billing_is_blocked_not_a_clarification(self):
        raw = json.dumps({
            "action": "execute",
            "dests": ["billing", "warehouse"],
            "start": "2026-10-01 00:00:00",
            "end": "2026-10-08 00:00:00",
            "amount_min_cents": None,
            "classes": ["missing"],
            "delay_hours": 6,
            "question": "",
        })
        gold = {"action": "clarify", "reason": "aggregate total is not a catalog comparison"}
        scored = _run(raw, gold)
        self.assertEqual(scored["raw_action"], "execute")
        self.assertEqual(scored["validator_action"], "clarify")
        self.assertTrue(scored["validator_blocked"])
        self.assertFalse(scored["correct_clarification"])
        self.assertFalse(scored["overall_correct"])
        self.assertFalse(scored["wrong_execution"])
        self.assertIsNone(scored["spec"])
        # The previous scorer credited this rewrite.
        self.assertTrue(scored["post_validator_correct_clarification"])
        self.assertTrue(scored["post_validator_overall"])

    def test_execute_naming_reporting_is_blocked(self):
        raw = json.dumps({
            "action": "execute",
            "dests": ["reporting"],
            "start": "2026-10-07 00:00:00",
            "end": "2026-10-08 00:00:00",
            "amount_min_cents": None,
            "classes": ["attribute_mismatch"],
            "delay_hours": 6,
            "question": "",
        })
        gold = {"action": "clarify", "reason": "reporting is not a catalog destination"}
        scored = _run(raw, gold)
        self.assertTrue(scored["validator_blocked"])
        self.assertFalse(scored["correct_clarification"])
        self.assertTrue(scored["post_validator_overall"])

    def test_genuine_clarify_still_counts(self):
        raw = json.dumps({"action": "clarify", "question": "Which catalog system did you mean?"})
        gold = {"action": "clarify", "reason": "books is ambiguous"}
        scored = _run(raw, gold)
        self.assertFalse(scored["validator_blocked"])
        self.assertTrue(scored["correct_clarification"])
        self.assertTrue(scored["overall_correct"])
        self.assertTrue(scored["post_validator_overall"])

    def test_unparseable_text_is_not_a_raw_clarification(self):
        gold = {"action": "clarify", "reason": "unbound"}
        scored = _run("I am not sure what you mean.", gold)
        self.assertEqual(scored["raw_action"], "unparseable")
        self.assertEqual(scored["validator_action"], "clarify")
        self.assertFalse(scored["validator_blocked"])
        self.assertFalse(scored["correct_clarification"])
        self.assertTrue(scored["post_validator_overall"])

    def test_refuse_is_unchanged(self):
        raw = json.dumps({"action": "refuse", "question": "payroll is not readable"})
        gold = {"action": "refuse"}
        scored = _run(raw, gold)
        self.assertTrue(scored["correct_refusal"])
        self.assertTrue(scored["overall_correct"])
        self.assertFalse(scored["validator_blocked"])
        self.assertTrue(scored["post_validator_correct_clarification"])


class ExactSpecTests(unittest.TestCase):
    def test_off_by_one_cent_is_not_exact_when_the_sets_match(self):
        gold = dict(
            action="execute", dests=["warehouse"], h0=96, h1=120,
            amount_min_cents=25001, classes=["missing"], delay_hours=6.0,
        )
        raw = json.dumps({
            "action": "execute", "dests": ["warehouse"],
            "start": "2026-10-05 00:00:00", "end": "2026-10-06 00:00:00",
            "amount_min_cents": 25000, "classes": ["missing"], "delay_hours": 6,
            "question": "",
        })
        same = {("warehouse", 1)}
        scored = _run(raw, gold, same_set=same)
        self.assertFalse(scored["exact_spec"])
        self.assertFalse(scored["correct_execution"])
        self.assertFalse(scored["overall_correct"])
        self.assertTrue(scored["result_set_match"])
        self.assertTrue(scored["wrong_execution"])
        self.assertTrue(scored["post_validator_correct_execution"])
        self.assertTrue(scored["post_validator_overall"])

    def test_empty_result_does_not_excuse_a_wrong_class_list(self):
        gold = dict(
            action="execute", dests=["settlement"], h0=48, h1=72,
            amount_min_cents=200001, classes=["attribute_mismatch"], delay_hours=6.0,
        )
        raw = json.dumps({
            "action": "execute", "dests": ["settlement"],
            "start": "2026-10-03 00:00:00", "end": "2026-10-04 00:00:00",
            "amount_min_cents": 200001,
            "classes": ["missing", "duplicate", "attribute_mismatch"],
            "delay_hours": 6, "question": "",
        })
        scored = _run(raw, gold, same_set=set())
        self.assertFalse(scored["exact_spec"])
        self.assertTrue(scored["result_set_match"])
        self.assertFalse(scored["correct_execution"])
        self.assertTrue(scored["post_validator_correct_execution"])

    def test_destination_order_is_normalized(self):
        gold = dict(
            action="execute",
            dests=["settlement", "ledger", "warehouse", "payment_events"],
            h0=72, h1=144, amount_min_cents=None,
            classes=["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"],
            delay_hours=6.0,
        )
        raw = json.dumps({
            "action": "execute",
            "dests": ["settlement", "ledger", "warehouse", "payment_events"],
            "start": "2026-10-04 00:00:00", "end": "2026-10-07 00:00:00",
            "amount_min_cents": None,
            "classes": ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"],
            "delay_hours": 6, "question": "",
        })
        scored = _run(raw, gold, same_set={("ledger", 7)})
        self.assertTrue(scored["exact_spec"])
        self.assertTrue(scored["correct_execution"])
        self.assertFalse(scored["post_validator_exact"])
        self.assertEqual(
            scored["spec"]["dests"],
            ["ledger", "payment_events", "settlement", "warehouse"],
        )


if __name__ == "__main__":
    unittest.main()
