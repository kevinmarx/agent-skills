import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURE = SKILL_DIR / "testdata" / "ready-plan.md"
sys.path.insert(0, str(SKILL_DIR))

import validate_plan


class ValidatePlanTests(unittest.TestCase):
    def setUp(self):
        self.text = FIXTURE.read_text(encoding="utf-8")
        self.plan = validate_plan.extract_block(self.text)

    def errors(self, plan):
        return validate_plan.validate(plan)[0]

    def test_fixture_is_valid_and_ready(self):
        errors, ready, held = validate_plan.validate(self.plan)
        self.assertEqual(errors, [])
        self.assertEqual(ready, ["S1"])
        self.assertEqual(held, [])

    def test_cli_prints_hash_and_enforces_expected_hash(self):
        digest = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
        self.assertEqual(validate_plan.main([str(FIXTURE), "--sha256", digest]), 0)
        self.assertEqual(validate_plan.main([str(FIXTURE), "--sha256", "0" * 64]), 1)

    def test_missing_or_duplicate_block_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_plan.extract_block("no block here")
        with self.assertRaises(ValueError):
            validate_plan.extract_block(self.text + self.text)

    def test_cross_slice_dependency_is_rejected(self):
        plan = copy.deepcopy(self.plan)
        plan["slices"][0]["depends_on"] = ["S0"]
        self.assertTrue(any("depends_on" in e for e in self.errors(plan)))

    def test_over_budget_needs_exception(self):
        plan = copy.deepcopy(self.plan)
        plan["slices"][0]["file_count"] = 4
        self.assertTrue(any("budget" in e for e in self.errors(plan)))
        plan["slices"][0]["budget_exception"] = "pending owner approval"
        self.assertTrue(any("approved budget_exception" in e for e in self.errors(plan)))
        plan["slices"][0]["budget_exception"] = {"approved_by": "owner", "source": "comment"}
        self.assertEqual(self.errors(plan), [])

    def test_over_budget_with_hold_is_provisional(self):
        plan = copy.deepcopy(self.plan)
        plan["slices"][0]["file_count"] = 6
        plan["status"] = "provisional"
        plan["holds"] = [{"id": "H1", "owner": "pm", "text": "approve 6 files", "blocks": ["S1"]}]
        errors, ready, held = validate_plan.validate(plan)
        self.assertEqual((errors, ready, held), ([], [], ["S1"]))

    def test_unowned_criterion_and_double_owner(self):
        plan = copy.deepcopy(self.plan)
        plan["criteria"].append({"id": "C3", "text": "x", "state": "partial"})
        self.assertTrue(any("C3" in e and "no slice" in e for e in self.errors(plan)))
        second = copy.deepcopy(plan["slices"][0])
        second.update({"id": "S2", "paths": ["other.go"], "owns": ["C1"]})
        plan["slices"].append(second)
        self.assertTrue(any("owned by both" in e for e in self.errors(plan)))

    def test_overlapping_paths_must_coalesce(self):
        plan = copy.deepcopy(self.plan)
        plan["criteria"].append({"id": "C3", "text": "x", "state": "not_started"})
        second = copy.deepcopy(plan["slices"][0])
        second.update({"id": "S2", "owns": ["C3"]})
        plan["slices"].append(second)
        self.assertTrue(any("coalesce" in e for e in self.errors(plan)))

    def test_ready_forbids_holds_and_provisional_reports_held(self):
        plan = copy.deepcopy(self.plan)
        plan["holds"] = [{"id": "H1", "owner": "pm", "text": "decide", "blocks": ["S1"]}]
        self.assertTrue(any("ready forbids" in e for e in self.errors(plan)))
        plan["status"] = "provisional"
        errors, ready, held = validate_plan.validate(plan)
        self.assertEqual((errors, ready, held), ([], [], ["S1"]))

    def test_later_must_need_known_slices(self):
        plan = copy.deepcopy(self.plan)
        plan["later"] = [{"id": "L1", "summary": "wire it", "needs": ["S1"]}]
        self.assertEqual(self.errors(plan), [])
        plan["later"][0]["needs"] = ["S9"]
        self.assertTrue(any("unknown slice" in e for e in self.errors(plan)))

    def test_hold_on_later_item_keeps_plan_ready(self):
        plan = copy.deepcopy(self.plan)
        plan["later"] = [{"id": "L1", "summary": "wire sharing", "needs": ["S1"]}]
        plan["holds"] = [{"id": "H1", "owner": "pm", "text": "decide sharing", "blocks": ["L1"]}]
        errors, ready, held = validate_plan.validate(plan)
        self.assertEqual((errors, ready, held), ([], ["S1"], []))
        plan["holds"][0]["blocks"] = ["L9"]
        self.assertTrue(any("unknown slice or later" in e for e in self.errors(plan)))

    def test_complete_requires_all_proven_and_no_slices(self):
        plan = copy.deepcopy(self.plan)
        plan["status"] = "complete"
        self.assertTrue(any("complete requires" in e for e in self.errors(plan)))
        plan["criteria"][0].update({"state": "proven", "evidence": "PR #2"})
        plan["slices"] = []
        self.assertEqual(self.errors(plan), [])

    def test_all_proven_must_not_claim_ready(self):
        plan = copy.deepcopy(self.plan)
        plan["criteria"][0].update({"state": "proven", "evidence": "PR #2"})
        plan["slices"] = []
        self.assertTrue(any("must be complete" in e for e in self.errors(plan)))


if __name__ == "__main__":
    unittest.main()
