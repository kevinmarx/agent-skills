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

Jira needs an [Atlassian API token](https://id.atlassian.com/manage-profile/security/api-tokens). Put these lines in `~/.secrets` (the script sources it when the variables aren't already in the environment):

```bash
export JIRA_EMAIL="you@totalexpert.com"
export JIRA_API_TOKEN="..."
```

To change the team projects, portfolio epics, result limits, Jira site or GitLab group prefix, edit the constants at the top of `status.sh`. `MYSTATUS_SECRETS_FILE` overrides the secrets path.

## Usage

```
/mystatus
```

## How it works

`status.sh` does all the fetching and formatting. The agent makes one Bash call and prints the output, so a run costs almost no tokens beyond the dashboard itself.

- **Jira:** two `POST /rest/api/3/search/jql` calls (search only) with basic auth. The token goes to curl via stdin config, not argv. Jira answers bad credentials with an anonymous HTTP 200, so the script requires the `X-AAccountId` response header and reports an auth error otherwise.
- **GitLab:** one `glab api graphql` call for authored and review-requested MRs, filtered and labeled with `jq`. Review state comes from each reviewer's `mergeRequestInteraction.reviewState`.
- **Rendering:** `jq` builds the markdown, including ref shortening (`legacy!12703`), empty sections and the "more exist" note.
- The three fetches run in parallel. A failing source prints an error with a fix hint in its own sections, and the rest still render.

## Requirements

- An Atlassian API token for the Total Expert site (see Install)
- curl
- [glab](https://gitlab.com/gitlab-org/cli) authenticated to gitlab.com
- [jq](https://jqlang.github.io/jq/)

## Supported hosts

Claude Code and GitHub Copilot CLI. No MCP server is needed.
