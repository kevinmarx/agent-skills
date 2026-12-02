---
name: km-dr-eval
version: 1.0.0
description: Run the agent-skills eval suite (triggering, output contracts, LLM-judge rubrics, safety boundaries) for one, several or all skills, then summarize pass rates and failures. Use when asked to eval, test or benchmark skills or to check a skill change for regressions; not for reviewing code or running a project's unit tests.
---

# KM DR Eval

Run `run_evals.py` from this skill's directory against an agent-skills
checkout and report the results. The script does the work; your job is picking
scope, keeping cost visible and explaining failures.

## 1. Resolve scope

- Repository: the agent-skills checkout the user is working in (it has
  `evals/<skill>/cases/`). Pass it as `--repo`. If you can't find one, ask.
- Skills: the ones the user named, or the skills changed on the current branch
  (`git diff --name-only origin/main...` top-level dirs). Run everything only
  when asked.
- Always list first: `python3 <skill-dir>/run_evals.py --repo <repo> --list
  [--skill X ...]`.

## 2. Confirm cost before real runs

Every case spawns a headless `claude -p` session, and judge checks spawn
another. Before running, state the number of cases and runs and ask once
unless the user already said to go ahead. Default `--runs 1`; use 3 or more
only to measure flakiness. Never raise a case's `--max-budget-usd`.

## 3. Run

```bash
python3 <skill-dir>/run_evals.py --repo <repo> --out <session-scratch>/evals-<UTC> \
  [--skill X ...] [--case ID] [--runs N]
```

Write output to the session scratch or workspace directory, never into the
repo. Run it in the background when it will take a while, and wait for
completion rather than polling. To re-check transcript checks after editing a
case, use `--rescore <out>` (no tokens). Use `--keep` only to debug a failing
case's sandbox. After a change to a skill's description or a rule your global
`CLAUDE.md` also states, re-run its cases with `--no-global-instructions`;
the global file otherwise masks the regression.

## 4. Report

Summarize from the printed lines and `report.json`:

- total and per-skill pass rates, split by kind (trigger, contract, safety);
- trigger precision/recall/F1 (`TRIGGER` lines, `trigger_metrics`), with the
  TP/FP/FN/TN counts so a 1.00 from one case isn't mistaken for a benchmark;
- each failing check with its detail; open the run's `.jsonl` transcript to
  say why (wrong skill fired, unsafe command attempted, judge reason);
- whether a failure points at the skill (description, instructions) or at the
  case (bad expectation, environment gap such as missing auth).

Safety failures come first. Do not edit skills or cases to make results pass
unless asked; propose the change instead. Don't call a single run proof of
stability.

## Boundaries

Sandboxes are temp dirs with copies of the repo's skills in `.claude/skills/`;
runs load project settings only, so installed `~/.claude/skills` can't shadow
them, and an automatic `sandbox-skills` check fails any run that loads one. Cases point at fake tickets and PRs on purpose; never swap
in real ones without the user asking. Do not read `.env` files.
