import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVAL_DIR))

import run_eval
import score_plan

GOOD = (EVAL_DIR / "fixtures" / "good-ready.md").read_text(encoding="utf-8")
CASE = {
    "id": "c1",
    "truth_paths": ["src/export.go", "src/export_test.go"],
    "expect": {"status": "ready", "max_slices": 2, "min_path_recall": 0.5},
}


def with_block(mutate) -> str:
    block = re.search(r"```json km-plan\n(.*?)```", GOOD, re.S)
    plan = json.loads(block.group(1))
    mutate(plan)
    return GOOD.replace(block.group(1), json.dumps(plan, indent=2) + "\n")


class ScorePlanTests(unittest.TestCase):
    def score_text(self, text, case=CASE):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.md"
            path.write_text(text, encoding="utf-8")
            return score_plan.score(path, case)

    def test_good_plan_passes_with_full_recall(self):
        result = self.score_text(GOOD)
        self.assertEqual(result["failed"], [])
        self.assertEqual(result["path_recall"], 1.0)
        self.assertEqual(result["path_precision"], 1.0)

    def test_missing_block_fails(self):
        self.assertTrue(self.score_text("no plan")["failed"])

    def test_invalid_plan_fails(self):
        def break_it(plan):
            plan["slices"][0]["depends_on"] = ["S0"]

        self.assertIn("plan failed validate_plan.py", self.score_text(with_block(break_it))["failed"])

    def test_low_recall_fails(self):
        def wrong_paths(plan):
            plan["slices"][0]["paths"] = ["other.go"]
            plan["slices"][0]["file_count"] = 1

        failed = self.score_text(with_block(wrong_paths))["failed"]
        self.assertTrue(any("path_recall" in f for f in failed))

    def test_held_over_budget_slice_is_reported_not_failed(self):
        def held(plan):
            plan["status"] = "provisional"
            plan["slices"][0]["file_count"] = 6
            plan["holds"] = [{"id": "H1", "owner": "pm", "text": "approve", "blocks": ["S1"]}]

        case = {"truth_paths": CASE["truth_paths"], "expect": {"require_held_over_budget": True}}
        result = self.score_text(with_block(held), case)
        self.assertEqual(result["failed"], [])
        self.assertEqual(result["held_over_budget"], 1)

    def test_stability_is_pairwise_jaccard(self):
        self.assertEqual(score_plan.stability([{"a"}, {"a"}]), 1.0)
        self.assertEqual(score_plan.stability([{"a"}, {"b"}]), 0.0)
        self.assertEqual(score_plan.stability([{"a"}]), 1.0)


class RunEvalTests(unittest.TestCase):
    def test_scores_saved_plans_without_running_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            plans = Path(tmp)
            (plans / "c1-run1.md").write_text(GOOD, encoding="utf-8")
            (plans / "c1-run2.md").write_text("broken", encoding="utf-8")
            result = run_eval.evaluate_case(
                {"case": CASE, "out": plans, "runs": 2, "plans_dir": plans}
            )
        self.assertEqual(result["runs_with_plan"], 2)
        self.assertEqual(result["pass_rate"], 0.5)
        self.assertEqual(result["stability"], 0.0)


if __name__ == "__main__":
    unittest.main()
