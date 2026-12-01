# KM Drive

`/km-drive <ticket>` is the loop that completes a burndown ticket:
`/km-burndown` plans a round of tiny (3 files or fewer) PRs, `/km-implement`
builds them, `ship-it` merges them, and the ticket is re-snapshotted until every
acceptance criterion is proven or a named hold stops the run.

Supported hosts: Claude Code (subagents, `ship-it`) and GitHub Copilot CLI
(fleet/autopilot; merge through the same gates). It is prompt-driven and has no
scripts; plan checking lives in `km-burndown/validate_plan.py`.

## Install

Install `km-drive`, `km-burndown`, `km-implement`, `km-architect-and-design` and
`ship-it` side by side (see the top-level README) so the skill can find
`validate_plan.py`.

## Use

```text
/km-architect-and-design  -> design, optionally a ticket
/km-drive <ticket-url>    -> rounds until done or a named hold
```

## Safety

Merging is limited to PRs the loop created, through `ship-it`. It stops on
no-progress rounds, holds, budgets and `max_rounds` (default 6). A file-budget
exception or owner decision always goes back to you.
