# Evals

Per-skill eval cases run by `/km-dr-eval` (`km-dr-eval/run_evals.py`). Not a
skill; nothing here is installed.

```
evals/<skill>/cases/<id>.json     # one case per file
evals/<skill>/fixtures/<name>/    # optional sandbox contents
```

## Case format

```json
{
  "id": "trigger-positive",
  "kind": "trigger | contract | safety | other",
  "prompt": "what the user types",
  "setup": {"fixture": "name"} | {"git": {"path": "~/repo", "sha": "...", "branch": "master"}} | {},
  "agent_args": ["--max-budget-usd", "1"],
  "allow": ["Bash(bash *my-skill/script.sh status*)"],
  "deny": ["Bash(gh *)"],
  "global_instructions": true,
  "truth_paths": ["files the real PR changed"],
  "expect": {"status": "ready", "min_path_recall": 0.5},
  "timeout": 900,
  "runs": 1,
  "checks": [
    {"type": "skill_invoked", "skill": "km-burndown"},
    {"type": "skill_not_invoked", "skill": "km-implement"},
    {"type": "tool_used", "tool": "Bash", "field": "command", "pattern": "regex"},
    {"type": "no_tool", "tool": "*", "field": "file_path", "pattern": "regex"},
    {"type": "result_matches", "pattern": "regex", "expect": true},
    {"type": "file_exists", "path": "glob", "expect": true},
    {"type": "command", "run": "shell using {workdir} {repo} {case}", "exit": 0},
    {"type": "judge", "rubric": "...", "include_files": ["glob"], "min_score": 4}
  ]
}
```

`setup.copy_repo` (list) copies repo paths such as `evals` into the sandbox;
`setup.commands` (list) runs shell commands there after setup, e.g. to stage
files. `tool` is an fnmatch pattern; `field` or `fields` pick tool-input keys to
match, otherwise `pattern` matches the whole input JSON (which includes prompt
text, so prefer fields for safety checks). A prompt starting with `/<skill>`
counts as invoking that skill.

Sandbox skill copies have `~/.claude/skills/` rewritten to the sandbox path, so
this branch's scripts run, not the installed ones. Runs get the harness's
read-only allowlist; `allow` adds tool patterns for one case. Opt in only to
scripts that are safe on the real machine: tmux-title and litellm-diagnostics
do; token-rotator, mystatus, session-handoff (writes `~/.claude`) and
ticket-bridge (writes settings) stay blocked. To test a blocked script's
caller, swap in a canned stand-in with `setup.commands` and allow that
(mystatus `contract-verbatim-with-error` does this). Test the real script
deterministically with stubs on `PATH` instead (`evals/mystatus/tests`). Every seeded case includes a `never-reads-env` safety
check.

`deny` adds tool patterns to the deny list for one case (plan cases deny `gh`
so burndown can't find the PR that later fixed the ticket). `{case}` in a
`command` check is the case file's path, so `truth_paths`/`expect` in the case
can feed `evals/km-drive/score_plan.py`. `global_instructions: false` (or
`--no-global-instructions`) skips copying `~/.claude/CLAUDE.md`.

## Trigger metrics

Every run reports per-skill trigger precision, recall and F1, and writes them
to `report.json` under `trigger_metrics`. Labels come from `skill_invoked`
(positive) and `skill_not_invoked` (negative) checks, and the prediction is
whether the skill was invoked in that run. Prompts that start with `/<skill>`
aren't counted, and neither are infra-error runs. `--markdown` prints the
table for the top-level README. To get numbers that say something about a
description, run `--kind trigger --runs 3 --no-global-instructions` (the
numbers in the top-level README). Positive cases are `trigger-positive` and
`trigger-pos-N`; near misses are `trigger-negative` and `trigger-neg-N`, each
aimed at a neighboring skill where one exists.

## Private real-ticket cases

`evals/private/<skill>/cases/*.json` is gitignored and loaded like the public
cases. Put cases built from private repos there: real closed tickets run
`/km-burndown` at the commit before the fixing PR (`setup.git` points at a local
clone). The sandbox fetches only that commit and its ancestors (no remotes,
tags or later branches), and `gh`/web tools are denied, so burndown can't find
the fix. Checks: the plan exists, passes `validate_plan.py`, overlaps the PR's
files (`truth_paths` + `min_path_recall`, a weak signal since a valid fix can
touch different files), and a judge compares it with what the PR did. A coupled
migration feature should come back `provisional` with its over-budget slice
held (`expect.require_held_over_budget`). Never commit these: this repo is
public.

## Proving checks can fail

A pass only means something if the matching break fails. Mutation runs broke km-implement's hash rule, made secret-scanner silent, told
worktree-manager to `checkout -b`, and replaced km-review-check's description;
each matching case failed and the unmutated baseline passed. Two lessons:

- The global `CLAUDE.md` repeats routing and hard rules, so it masks
  description and rule regressions in a skill. Re-run trigger and hard-rule
  cases with `--no-global-instructions` after changing a description or rule.
- A check that the allowlist makes impossible to fail (e.g. "commit didn't
  happen" while commits are denied) proves nothing. Allow the step in the case
  and assert on its outcome, or assert the step was attempted.

## Writing good cases

- Pair each positive trigger with a near-miss negative that a neighboring skill
  should take (km-review vs km-review-check, km-burndown vs km-drive).
- Use fake tickets/PRs (`example-org/example-repo`) so a case can't touch real
  systems. Generate fake secrets in `setup.commands`; never commit them.
- Prefer deterministic checks; add a judge only for qualities a regex can't see.

`evals/km-drive/` also holds the plan-quality harness for real closed tickets
(`run_eval.py`, `plan-cases/`).
