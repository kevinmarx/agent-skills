#!/usr/bin/env python3
"""Score a /km-burndown plan against an eval case.

Usage:
    score_plan.py PLAN.md [--case CASE.json]

Prints one JSON object: metrics plus a list of failed checks. Exit 1 when any
check fails. Stdlib only; reuses the km-burndown validator.
"""

import argparse
import itertools
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "km-burndown"))

import validate_plan  # noqa: E402


def slice_paths(plan: dict[str, Any]) -> set[str]:
    return {p for s in plan.get("slices", []) for p in s.get("paths", [])}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 1.0
    return len(left & right) / len(left | right)


def stability(path_sets: list[set[str]]) -> float:
    """Mean pairwise Jaccard of planned paths across repeated runs."""
    pairs = list(itertools.combinations(path_sets, 2))
    if not pairs:
        return 1.0
    return sum(jaccard(a, b) for a, b in pairs) / len(pairs)


def held_slice_ids(plan: dict[str, Any]) -> set[str]:
    return {sid for h in plan.get("holds", []) for sid in h.get("blocks", [])}


def metrics_for(plan: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    slices = plan.get("slices", [])
    criteria = plan.get("criteria", [])
    budget = plan.get("file_budget", validate_plan.DEFAULT_FILE_BUDGET)
    proven = sum(1 for c in criteria if c.get("state") == "proven")
    return {
        "valid": not errors,
        "validator_errors": errors,
        "status": plan.get("status"),
        "slices": len(slices),
        "max_file_count": max((s.get("file_count", 0) for s in slices), default=0),
        "within_budget": all(s.get("file_count", 0) <= budget for s in slices),
        "held_over_budget": sum(
            1 for s in slices
            if s.get("file_count", 0) > budget and s["id"] in held_slice_ids(plan)
        ),
        "later_items": len(plan.get("later", [])),
        "holds": len(plan.get("holds", [])),
        "proven_ratio": proven / len(criteria) if criteria else 0.0,
    }


def truth_metrics(plan: dict[str, Any], truth: list[str]) -> dict[str, float]:
    planned = slice_paths(plan)
    expected = set(truth)
    hit = planned & expected
    return {
        "path_recall": len(hit) / len(expected) if expected else 1.0,
        "path_precision": len(hit) / len(planned) if planned else 0.0,
    }


def run_checks(metrics: dict[str, Any], expect: dict[str, Any]) -> list[str]:
    failed: list[str] = []
    if not metrics["valid"]:
        failed.append("plan failed validate_plan.py")
    if "status" in expect and metrics["status"] != expect["status"]:
        failed.append(f"status {metrics['status']} != {expect['status']}")
    if expect.get("require_held_over_budget") and not metrics["held_over_budget"]:
        failed.append("expected an over-budget slice held for approval")
    if "max_slices" in expect and metrics["slices"] > expect["max_slices"]:
        failed.append(f"{metrics['slices']} slices > {expect['max_slices']}")
    if "min_path_recall" in expect and metrics.get("path_recall", 0.0) < expect["min_path_recall"]:
        failed.append(f"path_recall {metrics.get('path_recall', 0.0):.2f} < {expect['min_path_recall']}")
    if "min_path_precision" in expect and metrics.get("path_precision", 0.0) < expect["min_path_precision"]:
        failed.append(f"path_precision {metrics.get('path_precision', 0.0):.2f} < {expect['min_path_precision']}")
    return failed


def score(plan_path: Path, case: dict[str, Any]) -> dict[str, Any]:
    try:
        plan = validate_plan.extract_block(plan_path.read_text(encoding="utf-8"))
    except ValueError as error:
        return {"valid": False, "failed": [str(error)]}
    errors, _, _ = validate_plan.validate(plan)
    metrics = metrics_for(plan, errors)
    if case.get("truth_paths"):
        metrics.update(truth_metrics(plan, case["truth_paths"]))
    metrics["failed"] = run_checks(metrics, case.get("expect", {}))
    return metrics


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--case", type=Path)
    args = parser.parse_args(argv)
    case = json.loads(args.case.read_text()) if args.case else {}
    result = score(args.plan, case)
    print(json.dumps(result, indent=2))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
