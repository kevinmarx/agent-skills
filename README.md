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

Kevin's writing voice for emails, messages, posts and docs. Built from his
sent mail and his edits to Claude drafts: short, plain, specific, and nothing
he didn't ask for.

### mystatus

Morning dashboard showing Linear tickets and GitHub PRs scoped by organization. Run `/mystatus mai` or `/mystatus gm` to see what needs attention without visiting multiple UIs.

### tmux-title

Automatically sets your tmux tab title to describe what Claude Code is working on. Called proactively at the start of every task.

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
