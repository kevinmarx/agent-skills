---
name: tmux-title
version: 1.2.0
description: Set the tmux pane title (shown in the pane border, per split) to a 2-4 word summary of what Claude Code is working on. Optional. Use it when the session meaningfully changes trajectory, such as a new task starting or the work pivoting to a different goal. Skip it for follow-ups, clarifications, quick questions and further steps on the same task.
---

# tmux-title

Set the tmux pane title so the user can see what each Claude Code session is working on.

## When to Use

This is your call. Use it when the title would otherwise be wrong:
- A new task starts and the pane has no title yet, or still shows an old one
- The work pivots to a different goal (a new bug, a different feature or repo)

Skip it when:
- The current title still describes the work
- The message is a follow-up, a clarification or the next step of the same task
- The request is a one-off question with no real work behind it

## Usage

```bash
bash ~/.claude/skills/tmux-title/set-title.sh "eval scoring fix"
```

## Title Guidelines

- **2-4 words max** — it needs to fit in a tmux tab
- Describe the task, not the repo (the repo is already visible)
- Examples: `fix auth pool`, `add retry logic`, `browser eval debug`, `pr review`, `slides scorer`
- No punctuation, no prefixes, just the gist
