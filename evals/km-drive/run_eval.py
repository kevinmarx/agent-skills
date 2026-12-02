#!/usr/bin/env python3
"""Run /km-burndown on eval cases at their pre-work commit and score the plans.

Usage:
    run_eval.py --cases plan-cases/ --out OUT_DIR [--runs 3] [--agent-cmd "claude -p"]
    run_eval.py --cases plan-cases/ --out OUT_DIR --plans-dir EXISTING   # score only

Each case JSON: {"id", "repo_path", "base_sha", "ticket", "truth_paths",
"expect": {...}}. A detached worktree at base_sha is created per run so the
agent sees the repository as it was before the real work, and removed after.
Real runs cost tokens; use --plans-dir to re-score saved plans for free.
"""

import argparse
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from score_plan import score, stability, slice_paths, validate_plan

PROMPT = (
    "/km-burndown {ticket}\n\nWrite the plan to {out}. Do not implement, "
    "commit, or create any other file."
)
TIMEOUT_SECONDS = 1800


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def run_agent(options: dict[str, Any]) -> bool:
    """Run the agent in a detached worktree; return True if a plan was written."""
    repo = Path(options["case"]["repo_path"]).expanduser()
    with tempfile.TemporaryDirectory(prefix="km-eval-") as tmp:
        worktree = Path(tmp) / "wt"
        git(repo, "worktree", "add", "--detach", str(worktree), options["case"]["base_sha"])
        try:
            prompt = PROMPT.format(ticket=options["case"]["ticket"], out=options["plan_path"])
            subprocess.run(
                [*shlex.split(options["agent_cmd"]), prompt],
                cwd=worktree,
                timeout=TIMEOUT_SECONDS,
                check=False,
                capture_output=True,
            )
        except subprocess.TimeoutExpired:
            return False
        finally:
            git(repo, "worktree", "remove", "--force", str(worktree))
    return options["plan_path"].exists()


def plan_paths_for(options: dict[str, Any]) -> list[Path]:
    case_id = options["case"]["id"]
    if options.get("plans_dir"):
        return sorted(Path(options["plans_dir"]).glob(f"{case_id}-run*.md"))
    paths = []
    for run in range(1, options["runs"] + 1):
        plan_path = Path(options["out"]) / f"{case_id}-run{run}.md"
        if not plan_path.exists() and not run_agent({**options, "plan_path": plan_path}):
            continue
        paths.append(plan_path)
    return paths


def evaluate_case(options: dict[str, Any]) -> dict[str, Any]:
    plan_paths = plan_paths_for(options)
    runs = [score(path, options["case"]) for path in plan_paths]
    path_sets = []
    for path in plan_paths:
        try:
            path_sets.append(slice_paths(validate_plan.extract_block(path.read_text())))
        except ValueError:
            path_sets.append(set())
    return {
        "id": options["case"]["id"],
        "runs_requested": options.get("runs", len(plan_paths)),
        "runs_with_plan": len(plan_paths),
        "pass_rate": (
            sum(1 for r in runs if not r["failed"]) / len(runs) if runs else 0.0
        ),
        "stability": stability(path_sets),
        "runs": runs,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--agent-cmd", default="claude -p")
    parser.add_argument("--plans-dir", type=Path)
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    for case_file in sorted(args.cases.glob("*.json")):
        case = json.loads(case_file.read_text())
        results.append(
            evaluate_case(
                {
                    "case": case,
                    "out": args.out,
                    "runs": args.runs,
                    "agent_cmd": args.agent_cmd,
                    "plans_dir": args.plans_dir,
                }
            )
        )
    report = {"cases": results}
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    for item in results:
        print(
            f"{item['id']}: pass_rate={item['pass_rate']:.2f} "
            f"stability={item['stability']:.2f} plans={item['runs_with_plan']}"
        )
    return 0 if all(r["pass_rate"] == 1.0 for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
