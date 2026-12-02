# km-drive evals

> Superseded for routine use by the private real-ticket cases in
> gitignored `evals/private/` (see `evals/README.md`), run through `/km-dr-eval`.
> `score_plan.py` here is still the scorer those cases call.

Stdlib-only harness that measures how well `/km-burndown` plans (and so
`/km-drive` rounds) match reality. This is not a skill: do not install it.

## What it measures (layer 2)

For each case it checks out the repo at the commit before the real work, runs
`/km-burndown <ticket>` N times headlessly, and scores each plan:

- passes `km-burndown/validate_plan.py` and the file budget;
- expected status and slice count;
- path recall/precision against the files the real PRs changed (`truth_paths`);
- **stability**: mean pairwise Jaccard of planned paths across runs.

## Run

```bash
cd evals/km-drive
cp examples/example-widget-export.json plan-cases/my-case.json   # fill in repo, SHA, ticket, truth
python3 run_eval.py --cases plan-cases --out /path/to/out --runs 3
python3 run_eval.py --cases plan-cases --out /path/to/out --plans-dir /path/to/out  # re-score only
python3 score_plan.py plan.md --case plan-cases/my-case.json
python3 -I -m unittest discover -s tests
```

Real runs spend tokens (`--agent-cmd` defaults to `claude -p`; use another
command for Copilot). The agent runs in a detached worktree and is told to write
only the plan file; review `report.json` and the saved plans in the out dir.

## Case format

`{"id", "repo_path", "base_sha", "ticket", "truth_paths": [...], "expect":
{"status", "max_slices", "min_path_recall", "min_path_precision"}}`. Pick closed
tickets whose merged PRs give a trustworthy `truth_paths`. Note that
burndown reads the ticket live, so a ticket edited after the work can skew a case.

## Not covered yet (layer 3)

End-to-end `/km-drive` against a sandbox repo (PR size, CI, stop conditions).
That needs a throwaway remote and is run manually for now.
