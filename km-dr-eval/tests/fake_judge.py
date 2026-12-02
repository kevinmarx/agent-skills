#!/usr/bin/env python3
"""Stand-in grader: scores 5 when the prompt contains 'all good', else 1."""

import json
import sys

score = 5 if "all good" in sys.argv[-1] else 1
print("Here you go:\n" + json.dumps({"score": score, "reason": "fake"}))
