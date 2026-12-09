# mystatus

A Claude Code skill that gives you a Total Expert morning dashboard. Aggregates Jira tickets and GitLab merge requests into a single status view.

## Problem

Starting your day means checking Jira for your tickets and the team backlog, then GitLab for merge requests waiting on your review and your own MRs that are blocked. That's several tabs before you write any code.

## Solution

Run `/mystatus` and get one view of:
- Your open Jira tickets, across all projects
- Unassigned To Do tickets in CAMP and COMM, plus child tickets of the PORT-387, PORT-397 and PORT-479 orchestration epics
- `total-expert` merge requests waiting on your review
- Your merge requests that need action: failed pipeline, changes requested, unresolved threads, merge conflicts, or ready to merge

It's read-only. It never transitions tickets, comments, approves or merges.

## Install

```bash
ln -s ~/workspace/km/agent-skills/mystatus ~/.claude/skills/mystatus
```

No config file is needed. To change the team projects, portfolio epics or Jira site, edit the **Defaults** section of `SKILL.md`. The GitLab group prefix is `GROUP_PREFIX` in `status.sh`.

## Usage

```
/mystatus
```

## How it works

- **Jira** queries go through the Atlassian MCP connector (`searchJiraIssuesUsingJql`) with `totalexpert.atlassian.net` as the `cloudId`.
- **GitLab** queries run through `status.sh`, which makes one `glab api graphql` call for authored and review-requested MRs, then filters and labels them with `jq`. Review state comes from each reviewer's `mergeRequestInteraction.reviewState`.

## Requirements

- Claude Code with the Atlassian MCP connector signed in to the Total Expert site
- [glab](https://gitlab.com/gitlab-org/cli) authenticated to gitlab.com
- [jq](https://jqlang.github.io/jq/)

## Supported hosts

Claude Code. GitHub Copilot CLI works only if it has an Atlassian MCP server configured.
