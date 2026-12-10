"""Deterministic tests for mystatus/status.sh.

Stub `curl` and `glab` executables go first on PATH, so no network or real
credentials are touched. Run with:
    python3 -I -m unittest discover -s evals/mystatus/tests
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "mystatus" / "status.sh"
FAKE_TOKEN = "fake-token-for-tests"

STUB_CURL = r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps({"argv": args, "stdin": sys.stdin.read()}) + "\n")
body = json.loads(args[args.index("--data") + 1])
headers = args[args.index("-D") + 1]
mode = os.environ.get("STUB_JIRA_MODE", "ok")
which = "team" if "assignee is EMPTY" in body["jql"] else "mine"
with open(headers, "w") as handle:
    handle.write("HTTP/2 200\r\n")
    if mode != "anon":
        handle.write("x-aaccountid: test-account\r\n")
if mode == "http401":
    sys.stdout.write(json.dumps({"errorMessages": ["Unauthorized"]}) + "\n401")
    sys.exit(0)
fixtures = json.loads(os.environ["STUB_JIRA_FIXTURES"])
sys.stdout.write(json.dumps(fixtures[which] if mode == "ok" else {"issues": []}) + "\n200")
"""

STUB_GLAB = r"""#!/usr/bin/env python3
import os, sys
if os.environ.get("STUB_GLAB_MODE") == "fail":
    sys.stderr.write("401 Unauthorized")
    sys.exit(1)
sys.stdout.write(os.environ["STUB_GLAB_RESPONSE"])
"""


def issue(key, summary, status="To Do", priority="High"):
    return {"key": key, "fields": {"summary": summary, "status": {"name": status},
                                   "priority": {"name": priority}}}


JIRA = {
    "mine": {"issues": [issue("CAMP-1", "Fix the thing", "In Progress", "Highest"),
                        {"key": "CAMP-2", "fields": {"summary": "No priority", "status": {"name": "Backlog"}}}],
             "isLast": True},
    "team": {"issues": [issue("COMM-9", "Unowned work")], "nextPageToken": "abc", "isLast": False},
}


def reviewer(username, state):
    return {"username": username, "mergeRequestInteraction": {"reviewState": state}}


def gitlab_response():
    me = "me"
    review = [
        {"reference": "total-expert/developers/legacy!10", "title": "Needs eyes", "webUrl": "https://gl/10",
         "draft": False, "author": {"username": "ann"}, "reviewers": {"nodes": [reviewer(me, "UNREVIEWED")]}},
        {"reference": "total-expert/domain-services/sms/sms-service!11", "title": "Re-review", "webUrl": "https://gl/11",
         "draft": False, "author": {"username": "bob"}, "reviewers": {"nodes": [reviewer(me, "REVIEWED")]}},
        {"reference": "total-expert/developers/legacy!12", "title": "Approved already", "webUrl": "https://gl/12",
         "draft": False, "author": {"username": "cat"}, "reviewers": {"nodes": [reviewer(me, "APPROVED")]}},
        {"reference": "total-expert/developers/legacy!13", "title": "Draft", "webUrl": "https://gl/13",
         "draft": True, "author": {"username": "dan"}, "reviewers": {"nodes": [reviewer(me, "UNREVIEWED")]}},
        {"reference": "other-group/repo!14", "title": "Other group", "webUrl": "https://gl/14",
         "draft": False, "author": {"username": "eve"}, "reviewers": {"nodes": [reviewer(me, "UNREVIEWED")]}},
    ]
    authored = [
        {"reference": "total-expert/developers/legacy!20", "title": "Broken", "webUrl": "https://gl/20",
         "draft": False, "conflicts": True, "detailedMergeStatus": "CONFLICT",
         "headPipeline": {"status": "FAILED"},
         "discussions": {"nodes": [{"resolvable": True, "resolved": False}]},
         "reviewers": {"nodes": [reviewer("ann", "REQUESTED_CHANGES")]}},
        {"reference": "total-expert/developers/legacy!21", "title": "Draft with threads", "webUrl": "https://gl/21",
         "draft": True, "conflicts": False, "detailedMergeStatus": "DRAFT_STATUS",
         "headPipeline": {"status": "FAILED"},
         "discussions": {"nodes": [{"resolvable": True, "resolved": False}]},
         "reviewers": {"nodes": []}},
        {"reference": "total-expert/developers/legacy!22", "title": "Ship it", "webUrl": "https://gl/22",
         "draft": False, "conflicts": False, "detailedMergeStatus": "MERGEABLE",
         "headPipeline": {"status": "SUCCESS"}, "discussions": {"nodes": []}, "reviewers": {"nodes": []}},
        {"reference": "total-expert/developers/legacy!23", "title": "Waiting quietly", "webUrl": "https://gl/23",
         "draft": False, "conflicts": False, "detailedMergeStatus": "NOT_APPROVED",
         "headPipeline": {"status": "SUCCESS"}, "discussions": {"nodes": []}, "reviewers": {"nodes": []}},
    ]
    return json.dumps({"data": {"currentUser": {
        "username": me,
        "authoredMergeRequests": {"nodes": authored},
        "reviewRequestedMergeRequests": {"nodes": review},
    }}})


def write_stub(directory, name, source):
    path = directory / name
    path.write_text(source, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class StatusScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        write_stub(bin_dir, "curl", STUB_CURL)
        write_stub(bin_dir, "glab", STUB_GLAB)
        tool_dirs = {str(Path(shutil.which(tool)).parent) for tool in ("jq", "python3", "bash")}
        self.log = self.tmp / "curl.log"
        self.env = {
            "PATH": os.pathsep.join([str(bin_dir), *sorted(tool_dirs), "/usr/bin", "/bin"]),
            "HOME": str(self.tmp),
            "MYSTATUS_SECRETS_FILE": str(self.tmp / "no-secrets"),
            "JIRA_EMAIL": "tester@example.com",
            "JIRA_API_TOKEN": FAKE_TOKEN,
            "STUB_LOG": str(self.log),
            "STUB_JIRA_FIXTURES": json.dumps(JIRA),
            "STUB_GLAB_RESPONSE": gitlab_response(),
        }

    def run_script(self, **overrides):
        env = {**self.env, **overrides}
        env = {key: value for key, value in env.items() if value is not None}
        result = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_renders_all_sections(self):
        out = self.run_script()
        self.assertTrue(out.startswith("## Morning Status — Total Expert\n"))
        self.assertIn("### My Jira Tickets (2)\n"
                      "- [CAMP-1](https://totalexpert.atlassian.net/browse/CAMP-1) [In Progress] Fix the thing — Highest\n"
                      "- [CAMP-2](https://totalexpert.atlassian.net/browse/CAMP-2) [Backlog] No priority — None\n", out)
        self.assertIn("### Unassigned Team Tickets (1)\n"
                      "- [COMM-9](https://totalexpert.atlassian.net/browse/COMM-9) [To Do] Unowned work — High\n"
                      "_(showing 1, more exist)_\n", out)

    def test_review_filters_and_ref_shortening(self):
        out = self.run_script()
        self.assertIn("### MRs Needing My Review (2)\n"
                      "- [legacy!10](https://gl/10) — \"Needs eyes\" by @ann\n"
                      "- [sms/sms-service!11](https://gl/11) — \"Re-review\" by @bob (reviewed, awaiting re-review)\n",
                      out)
        for hidden in ("!12", "!13", "!14"):
            self.assertNotIn(hidden, out)

    def test_needs_action_reasons(self):
        out = self.run_script()
        self.assertIn("### My MRs Needing Action (3)\n", out)
        self.assertIn("- [legacy!20](https://gl/20) — \"Broken\" — Pipeline failed | Changes requested by ann"
                      " | 1 unresolved thread(s) | Merge conflicts\n", out)
        self.assertIn("- [legacy!21](https://gl/21) — \"Draft with threads\" — Draft · Pipeline failed\n", out)
        self.assertIn("- [legacy!22](https://gl/22) — \"Ship it\" — Ready to merge\n", out)
        self.assertNotIn("!23", out)

    def test_empty_sections(self):
        empty = json.dumps({"mine": {"issues": [], "isLast": True}, "team": {"issues": [], "isLast": True}})
        gitlab = json.dumps({"data": {"currentUser": {"username": "me",
                                                      "authoredMergeRequests": {"nodes": []},
                                                      "reviewRequestedMergeRequests": {"nodes": []}}}})
        out = self.run_script(STUB_JIRA_FIXTURES=empty, STUB_GLAB_RESPONSE=gitlab)
        self.assertEqual(out.count("Nothing here"), 4)
        self.assertIn("### My Jira Tickets (0)\nNothing here\n", out)

    def test_anonymous_jira_response_is_an_auth_error(self):
        out = self.run_script(STUB_JIRA_MODE="anon")
        self.assertIn("### My Jira Tickets (?)\nJira error: authentication failed (anonymous response)", out)
        self.assertNotIn("Nothing here", out)
        self.assertIn("### MRs Needing My Review (2)", out)

    def test_jira_http_error_keeps_gitlab(self):
        out = self.run_script(STUB_JIRA_MODE="http401")
        self.assertIn("Jira error: HTTP 401: Unauthorized", out)
        self.assertIn("### My MRs Needing Action (3)", out)

    def test_missing_credentials_skip_jira_calls(self):
        out = self.run_script(JIRA_EMAIL=None)
        self.assertIn("Jira error: JIRA_EMAIL or JIRA_API_TOKEN is not set", out)
        self.assertFalse(self.log.exists())

    def test_credentials_loaded_from_secrets_file(self):
        secrets = self.tmp / "secrets"
        secrets.write_text(f'export JIRA_EMAIL="tester@example.com"\nexport JIRA_API_TOKEN="{FAKE_TOKEN}"\n')
        out = self.run_script(JIRA_EMAIL=None, JIRA_API_TOKEN=None, MYSTATUS_SECRETS_FILE=str(secrets))
        self.assertIn("### My Jira Tickets (2)", out)

    def test_gitlab_failure_keeps_jira(self):
        out = self.run_script(STUB_GLAB_MODE="fail")
        self.assertIn("### MRs Needing My Review (?)\nGitLab error: glab api graphql failed: 401 Unauthorized", out)
        self.assertIn("`! glab auth login`", out)
        self.assertIn("### My Jira Tickets (2)", out)

    def test_token_never_in_argv(self):
        self.run_script()
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertNotIn(FAKE_TOKEN, " ".join(call["argv"]))
            self.assertIn(FAKE_TOKEN, call["stdin"])
            self.assertNotIn("-u", call["argv"])


if __name__ == "__main__":
    unittest.main()
