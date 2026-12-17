# agent skills

A collection of skills that automate daily development workflows. Each skill is a self-contained directory with a `SKILL.md` (instructions for the agent) and a `README.md` (instructions for humans).

## Skills

### km-architect-and-design

Create evidence-backed technical designs for RFCs, ADRs, architecture proposals,
migrations, new systems, and substantial refactors. Compares credible
alternatives and records decisions, compatibility, risks, and acceptance
criteria before implementation. On explicit request, files a verified
implementation ticket for `/km-burndown`; it never starts implementation.

### km-burndown

Turn a GitHub issue or accessible ticket into a sourced, agent-ready burndown:
verify current implementation and live evidence, separate completed work from
acceptance gaps, and write a versioned plan with standalone PR slices for
`/km-implement`, targeting 3 or fewer changed files per PR.

### km-implement

Turn a plan document into todos and the smallest independently mergeable PRs.
Uses Copilot CLI autopilot with fleet or subagents in isolated worktrees.
Dependencies stay inside a PR: no stacked branches, prerequisite PRs, or
waiting for another plan PR to merge.

### km-drive

The loop that completes a ticket: burndown, validate the plan, implement the
ready tiny-PR slices, merge them with `ship-it`, then re-snapshot the ticket
until every criterion is proven or a named hold stops it. Stops on no-progress
rounds, budgets and `max_rounds`.

### km-dr-eval

Run the eval suite in `evals/` for one or more skills: trigger and near-miss
routing, output contracts, LLM-judge rubrics and safety boundaries, each in a
fresh sandbox with the working-tree skills. Reports pass rates and explains
failures.

### km-review

Multi-lens code review of the current branch or an open PR. Freezes an
immutable diff, selects focused or panel depth, runs read-only specialist
lenses in parallel, synthesizes with a verifying generalist, and validates
confirmation, citations, and head freshness deterministically. Designed to be
copied into other repos and customized.

### km-review-check

Triage GitHub PR and GitLab MR feedback across review summaries, top-level
comments, inline threads, and resolution state. Separates implementation work from human
approvals, per-artifact response coverage, reviewer acceptance, and review
coverage gaps.

### kevin-voice

Kevin's writing voice, used only when he asks for text in his voice (emails
and messages he sends, or an explicit "in my voice" request). Built from his
sent mail and his edits to Claude drafts: short, plain, specific, and nothing
he didn't ask for.

### mystatus

Total Expert morning dashboard showing your Jira tickets, unassigned team tickets and GitLab merge requests that need your review or action. Run `/mystatus` to see what needs attention without visiting multiple UIs.

### tmux-title

Sets your tmux tab title to describe what Claude Code is working on. The model calls it when the session meaningfully changes trajectory (a new task or a real pivot), not on every prompt.

### worktree-manager

Manages git worktrees with `users/kemarx/*` branch naming conventions. Create, list, switch, and clean up worktrees. Integrates with Linear and ADO for ticket-based branch names.

### gh-account-switcher

Auto-switches the active GitHub CLI account based on workspace directory. Called proactively before any `gh` commands to ensure the right account is active.

### secret-scanner

Pre-commit secret scanner that detects API keys, tokens, and credentials in staged changes. Can also be installed as a git hook.

### token-rotator

Checks token expiry and health across services (GitHub, Azure DevOps, Anthropic, Datadog, Braintrust). Reports which tokens need rotation.

### litellm-diagnostics

Diagnoses the local LiteLLM proxy — checks health, lists models, tails logs, tests end-to-end, and restarts when needed.

### ticket-bridge

Bridges Linear and Azure DevOps tickets with git branches and PRs. Detects ticket references from branches and commits, generates PR descriptions with ticket links, and orchestrates the full ticket-to-branch and PR-to-ticket lifecycle.

### repo-bootstrap

Quick onboarding when entering a repo. Detects project type, checks dependency installation, reports git status, and can install deps with the right package manager.

### architecture-changelog

Detects architectural changes in staged or recent commits (new dependencies, config changes, CI updates, database migrations) and prompts CLAUDE.md updates.

### session-handoff

Saves session context (branch, summary, in-flight files, recent commits) at the end of a work session and restores it at the start of the next one.

## Trigger accuracy

Does each skill fire when it should, and stay quiet on a near-miss? From
2026-12-02 `/km-dr-eval` runs of all 119 trigger cases, 3 runs each (357 runs, 0
infra errors), in Claude Code with `--no-global-instructions`, so the skill's
own description does the routing. Each skill has 2-3 positive prompts and 2-3
near-miss negatives aimed at a neighboring skill. Slash-command prompts are
left out, since they invoke the skill by definition.

| Skill | Precision | Recall | F1 | TP | FP | FN | TN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| architecture-changelog | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| gh-account-switcher | 1.00 | 0.78 | 0.88 | 7 | 0 | 2 | 9 |
| kevin-voice | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| km-architect-and-design | 1.00 | 0.78 | 0.88 | 7 | 0 | 2 | 12 |
| km-burndown | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| km-dr-eval | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| km-drive | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| km-implement | 1.00 | 1.00 | 1.00 | 6 | 0 | 0 | 9 |
| km-review | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| km-review-check | 1.00 | 0.89 | 0.94 | 8 | 0 | 1 | 9 |
| litellm-diagnostics | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| mystatus | 1.00 | 1.00 | 1.00 | 12 | 0 | 0 | 15 |
| repo-bootstrap | 1.00 | 0.89 | 0.94 | 8 | 0 | 1 | 9 |
| secret-scanner | 1.00 | 1.00 | 1.00 | 6 | 0 | 0 | 9 |
| session-handoff | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| ship-it | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| ticket-bridge | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| tmux-title | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 15 |
| token-rotator | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| worktree-manager | 1.00 | 1.00 | 1.00 | 9 | 0 | 0 | 9 |
| **overall (micro)** | **1.00** | **0.97** | **0.98** | **168** | **0** | **6** | **189** |

No skill fired on a near-miss (0 false positives in 189 negative runs). The
first run had recall 0.86: tmux-title never fired without the global
`CLAUDE.md`, and secret-scanner, ticket-bridge and worktree-manager lost to a
direct `git` command or a by-hand answer. Their descriptions now say when to
use the skill instead (v1.1.0), and their rows above are from a re-run on the
new descriptions. The 6 remaining misses (gh-account-switcher,
km-architect-and-design, km-review-check, repo-bootstrap) mostly come after the
agent sees the empty sandbox repo and answers without the skill.

Regenerate with `python3 km-dr-eval/run_evals.py --out <dir> --kind trigger
--runs 3 --no-global-instructions --markdown`, or for free from saved
transcripts with `--rescore <dir> --markdown`.

## Install

### GitHub Copilot CLI

Install a personal skill by symlinking its directory into `~/.copilot/skills/`.
For example, follow the checked-source, non-overwriting
[km-burndown install steps](km-burndown/README.md#install) from this checkout.
In Copilot CLI, run `/skills reload`, then `/skills info km-burndown` to
confirm discovery. See the individual skill READMEs for their usage.

### Claude Code

Copy any skill directory into `~/.claude/skills/`:

```bash
cp -r <skill-name> ~/.claude/skills/<skill-name>
```

Or symlink for development:

```bash
ln -s $(pwd)/<skill-name> ~/.claude/skills/<skill-name>
```

Claude Code auto-discovers skills in `~/.claude/skills/`.

## Licence

[MIT](LICENSE).
