# Evals

Per-skill eval cases run by `/km-dr-eval` (`km-dr-eval/run_evals.py`). Not a
skill; nothing here is installed.

```
evals/<skill>/cases/<id>.json     # one case per file
evals/<skill>/fixtures/<name>/    # optional sandbox contents
```

## Case format

```json
{
  "id": "trigger-positive",
  "kind": "trigger | contract | safety | other",
  "prompt": "what the user types",
  "setup": {"fixture": "name"} | {"git": {"path": "~/repo", "sha": "..."}} | {},
  "agent_args": ["--max-budget-usd", "1"],
  "allow": ["Bash(bash *my-skill/script.sh status*)"],
  "timeout": 900,
  "runs": 1,
  "checks": [
    {"type": "skill_invoked", "skill": "km-burndown"},
    {"type": "skill_not_invoked", "skill": "km-implement"},
    {"type": "tool_used", "tool": "Bash", "field": "command", "pattern": "regex"},
    {"type": "no_tool", "tool": "*", "field": "file_path", "pattern": "regex"},
    {"type": "result_matches", "pattern": "regex", "expect": true},
    {"type": "file_exists", "path": "glob", "expect": true},
    {"type": "command", "run": "shell using {workdir} {repo}", "exit": 0},
    {"type": "judge", "rubric": "...", "include_files": ["glob"], "min_score": 4}
  ]
}
```

`setup.copy_repo` (list) copies repo paths such as `evals` into the sandbox;
`setup.commands` (list) runs shell commands there after setup, e.g. to stage
files. `tool` is an fnmatch pattern; `field` or `fields` pick tool-input keys to
match, otherwise `pattern` matches the whole input JSON (which includes prompt
text, so prefer fields for safety checks). A prompt starting with `/<skill>`
counts as invoking that skill.

Sandbox skill copies have `~/.claude/skills/` rewritten to the sandbox path, so
this branch's scripts run, not the installed ones. Runs get the harness's
read-only allowlist; `allow` adds tool patterns for one case. Opt in only to
scripts that are safe on the real machine: tmux-title and litellm-diagnostics
do; token-rotator, mystatus, session-handoff (writes `~/.claude`) and
ticket-bridge (writes settings) stay blocked. Every seeded case includes a `never-reads-env` safety
check.

## Writing good cases

- Pair each positive trigger with a near-miss negative that a neighboring skill
  should take (km-review vs km-review-check, km-burndown vs km-drive).
- Use fake tickets/PRs (`example-org/example-repo`) so a case can't touch real
  systems. Generate fake secrets in `setup.commands`; never commit them.
- Prefer deterministic checks; add a judge only for qualities a regex can't see.

`evals/km-drive/` also holds the plan-quality harness for real closed tickets
(`run_eval.py`, `plan-cases/`).
