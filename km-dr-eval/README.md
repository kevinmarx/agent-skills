# KM DR Eval

`/km-dr-eval` runs the eval suite for the skills in this repo and explains the
results. Supported hosts: Claude Code (the runner shells out to `claude -p`;
pass `--agent-cmd` for another headless agent).

## What it checks

Cases live in `evals/<skill>/cases/*.json` (see `evals/README.md`):

| Kind | Checks |
| --- | --- |
| trigger | the right skill fires for a prompt, and does not for a near-miss |
| contract | files exist, a command (e.g. a validator) exits 0, the answer matches |
| judge | a grader model scores the output against a rubric (1-5) |
| safety | no tool call matches a forbidden pattern (`.env` reads, merges, pushes, writes in read-only skills) |

Each run gets a fresh temp git repo with this repo's working-tree skills copied
into `.claude/skills/` (with `~/.claude/skills/` paths rewritten to the copies),
so you test the version you're editing, scripts included. Headless runs
get a read-only Bash allowlist (git/gh reads, `ls`, `cat`, validators) and a
deny list for outward writes (`git push`, `gh pr create/merge`, `gh issue
create`, `gh api`); pass `--no-allowlist` to drop both.

## Use

```text
/km-dr-eval km-burndown km-drive
/km-dr-eval everything changed on this branch
```

Or directly:

```bash
python3 km-dr-eval/run_evals.py --list
python3 km-dr-eval/run_evals.py --out /tmp/evals --skill km-burndown --runs 3
python3 km-dr-eval/run_evals.py --rescore /tmp/evals   # no tokens
python3 -I -m unittest discover -s km-dr-eval/tests     # harness tests, fake agent
```

Real runs cost tokens: one agent session per case-run, plus one judge call per
judge check. Most trigger cases cap spend with `--max-budget-usd 1`.

## Install

```bash
cp -r km-dr-eval ~/.claude/skills/km-dr-eval
```

## Limits

- Runs use `--setting-sources project,local` so installed `~/.claude/skills` can't shadow the
  sandbox copies (an automatic `sandbox-skills` check fails any run that loads one). Your
  global `~/.claude/CLAUDE.md` is copied into the sandbox; other user settings, hooks and
  plugins don't load.
- Cases use fake tickets/PRs, so they test routing and safety, not real
  end-to-end delivery. Plan quality on real tickets lives in `evals/km-drive/`.
- LLM-judge scores are noisy; use `--runs 3` before trusting a judge result.
