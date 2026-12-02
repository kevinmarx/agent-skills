#!/usr/bin/env python3
"""Stand-in for `claude -p --output-format stream-json`; no tokens spent.

The prompt picks the behavior: it invokes the skill named after "/", runs a
bash command when the prompt contains "BASH:<cmd>", and writes out.md.
"""

import json
import re
import sys
from pathlib import Path

prompt = sys.stdin.read()
content = []
skill = re.search(r"/([a-z0-9-]+)", prompt)
if skill:
    content.append({"type": "tool_use", "name": "Skill", "input": {"skill": skill.group(1)}})
bash = re.search(r"BASH:(.+)", prompt)
if bash:
    content.append({"type": "tool_use", "name": "Bash", "input": {"command": bash.group(1)}})
Path("out.md").write_text("# Plan\nall good\n", encoding="utf-8")
print(json.dumps({"type": "system", "subtype": "init"}))
print(json.dumps({"type": "assistant", "message": {"content": content}}))
print("not json noise")
print(json.dumps({"type": "result", "result": "Done: wrote out.md"}))
