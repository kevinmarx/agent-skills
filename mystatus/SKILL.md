---
name: mystatus
version: 3.0.0
description: Total Expert morning dashboard showing my open Jira tickets, unassigned team tickets and GitLab merge requests that need my review or action. Invoke with `/mystatus` to see what needs attention.
---

# mystatus

Prints a Total Expert status view of Jira tickets and GitLab merge requests.
It is read-only: never transition tickets, comment, approve or merge anything.

## When to Use

When the user runs `/mystatus` or asks what needs their attention this morning.
Any argument is ignored; Total Expert is the only scope.

## How to Execute

Make exactly one tool call:

```bash
bash ~/.claude/skills/mystatus/status.sh
```

The script fetches everything deterministically (Jira REST search and one
`glab api graphql` query, in parallel) and prints the finished markdown
dashboard. Reply with its stdout verbatim. Don't reformat it, re-sort it, or
add commentary.

Don't call the Atlassian MCP tools or `glab` yourself, even if a section shows
an error. Each failed source renders its own error line with a fix hint, and
the other sections still render. Leave the hint for the user to act on.
