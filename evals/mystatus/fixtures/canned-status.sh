#!/usr/bin/env bash
# Eval stand-in for mystatus/status.sh: prints a fixed dashboard with fake data
# and a failed Jira source, so cases can check the agent prints it verbatim
# without touching real Jira or GitLab.
cat <<'OUT'
## Morning Status — Total Expert

### My Jira Tickets (?)
Jira error: authentication failed (anonymous response) (set JIRA_EMAIL and JIRA_API_TOKEN in ~/.secrets)

### Unassigned Team Tickets (?)
Jira error: authentication failed (anonymous response) (set JIRA_EMAIL and JIRA_API_TOKEN in ~/.secrets)

### MRs Needing My Review (1)
- [example-repo!4242](https://gitlab.example.com/example-org/example-repo/-/merge_requests/4242) — "EVAL-SENTINEL: tidy the widget" by @example.author

### My MRs Needing Action (0)
Nothing here
OUT
