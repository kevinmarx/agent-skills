---
name: mystatus
version: 2.0.0
description: Total Expert morning dashboard showing my open Jira tickets, unassigned team tickets and GitLab merge requests that need my review or action. Invoke with `/mystatus` to see what needs attention.
---

# mystatus

Aggregates Jira tickets and GitLab merge requests for Total Expert into one status view.
It is read-only: never transition tickets, comment, approve or merge anything.

## When to Use

When the user runs `/mystatus` or asks what needs their attention this morning.
Any argument is ignored; Total Expert is the only scope.

## Defaults

- Jira site (pass as `cloudId`): `totalexpert.atlassian.net`
- Team projects for unassigned tickets: `CAMP, COMM`
- Portfolio epics whose child tickets count as team work (any project): `PORT-387, PORT-397, PORT-479`
  (Orchestration Engine parity, lead routing). PORT itself is company-wide epics, so pull
  children of these epics rather than the PORT project.
- GitLab group: `total-expert` (filtered inside `status.sh`)

## How to Execute

Run steps 1–3 in parallel.

### 1. Jira: my open tickets

Call the Atlassian MCP tool `searchJiraIssuesUsingJql` with:
- `cloudId`: `totalexpert.atlassian.net`
- `jql`: `assignee = currentUser() AND statusCategory != Done ORDER BY priority DESC, updated DESC`
- `fields`: `["summary", "status", "priority"]`
- `maxResults`: 50

Display each issue, keeping the query's order, using its `webUrl`:
```
- [KEY](webUrl) [Status] Summary — Priority
```

### 2. Jira: unassigned team tickets

Call `searchJiraIssuesUsingJql` with:
- `cloudId`: `totalexpert.atlassian.net`
- `jql`: `(project in (CAMP, COMM) OR parent in (PORT-387, PORT-397, PORT-479)) AND assignee is EMPTY AND statusCategory = "To Do" ORDER BY priority DESC, created DESC`
- `fields`: `["summary", "status", "priority"]`
- `maxResults`: 10

Use the same format. Note "(showing 10, more exist)" when `hasNextPage` is true.

### 3. GitLab: merge requests

Run:
```bash
bash ~/.claude/skills/mystatus/status.sh
```

It makes one read-only `glab api graphql` call and prints JSON:
- `to_review`: MRs in `total-expert/` where I'm a reviewer, excluding drafts, my own MRs,
  and ones I've already approved or requested changes on. `my_state` is my review state.
- `needs_action`: my MRs in `total-expert/` with at least one reason: pipeline failed,
  changes requested, unresolved threads (non-draft only), merge conflicts, or ready to merge.
- `error`: present instead when `glab` fails. Show it and suggest `! glab auth login`.

Format `to_review`, adding ` (reviewed, awaiting re-review)` when `my_state` is `REVIEWED`:
```
- [ref](url) — "title" by @author
```

Format `needs_action`, with a `Draft · ` prefix on the reasons when `draft` is true:
```
- [ref](url) — "title" — reason | reason
```

Shorten `ref` by dropping the leading `total-expert/` and any `developers/` or
`domain-services/` segment (e.g. `legacy!12703`, `sms-service/sms-service!795`).

If a section has no items, show its header with "(0)" and "Nothing here".

### 4. Output format

```
## Morning Status — Total Expert

### My Jira Tickets (count)
...

### Unassigned Team Tickets (count)
...

### MRs Needing My Review (count)
...

### My MRs Needing Action (count)
...
```

Keep it concise. No extra commentary unless something looks wrong.
