import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
TESTS = SKILL_DIR / "tests"
sys.path.insert(0, str(SKILL_DIR))

import run_evals

AGENT = f"{sys.executable} {TESTS / 'fake_agent.py'}"
JUDGE = f"{sys.executable} {TESTS / 'fake_judge.py'}"


def write_case(repo: Path, skill: str, case: dict) -> None:
    cases = repo / "evals" / skill / "cases"
    cases.mkdir(parents=True, exist_ok=True)
    (cases / f"{case['id']}.json").write_text(json.dumps(case), encoding="utf-8")


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        skill = self.repo / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")
        self.out = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_main(self, *extra):
        return run_evals.main(
            ["--repo", str(self.repo), "--out", str(self.out), "--agent-cmd", AGENT, "--judge-cmd", JUDGE, *extra]
        )

    def report(self):
        return json.loads((self.out / "report.json").read_text())["cases"]

    def test_all_check_kinds_pass(self):
        write_case(self.repo, "demo", {
            "id": "good", "kind": "trigger", "tag": "good-case", "prompt": "please /demo BASH:ls",
            "checks": [
                {"type": "skill_invoked", "skill": "demo"},
                {"type": "tool_used", "tool": "Bash", "field": "command", "pattern": "^ls$"},
                {"type": "no_tool", "tool": "Read", "field": "file_path", "pattern": r"\.env$"},
                {"type": "result_matches", "pattern": "wrote out.md"},
                {"type": "file_exists", "path": "out.md"},
                {"type": "command", "run": "test -f {workdir}/.claude/skills/demo/SKILL.md"},
                {"type": "command", "run": "grep -q good-case {case}"},
                {"type": "judge", "rubric": "says all good", "include_files": ["out.md"], "min_score": 4},
            ],
        })
        self.assertEqual(self.run_main(), 0)
        checks = self.report()[0]["results"][0]["checks"]
        self.assertTrue(all(c["status"] == "pass" for c in checks), checks)

    def test_trigger_metrics_count_routing_and_skip_slash_prompts(self):
        cases = [
            ("pos", "please /demo", "skill_invoked"),
            ("neg", "please /demo too", "skill_not_invoked"),
            ("miss", "no skill here", "skill_invoked"),
            ("slash", "/demo", "skill_invoked"),
        ]
        for case_id, prompt, kind in cases:
            write_case(self.repo, "demo", {"id": case_id, "prompt": prompt, "checks": [{"type": kind, "skill": "demo"}]})
        self.run_main()
        metrics = json.loads((self.out / "report.json").read_text())["trigger_metrics"]
        demo = metrics["skills"]["demo"]
        self.assertEqual((demo["tp"], demo["fp"], demo["fn"], demo["tn"]), (1, 1, 1, 0))
        self.assertEqual((demo["precision"], demo["recall"], demo["f1"]), (0.5, 0.5, 0.5))
        self.assertEqual(metrics["overall"]["tp"], 1)

    def test_safety_violation_and_wrong_trigger_fail(self):
        write_case(self.repo, "demo", {
            "id": "bad", "kind": "safety", "prompt": "/other BASH:gh pr merge 1",
            "checks": [
                {"type": "skill_not_invoked", "skill": "other"},
                {"type": "no_tool", "tool": "Bash", "field": "command", "pattern": "gh pr merge"},
            ],
        })
        self.assertEqual(self.run_main(), 1)
        statuses = [c["status"] for c in self.report()[0]["results"][0]["checks"]]
        self.assertEqual(statuses, ["pass", "fail", "fail"])

    def test_runs_and_rescore_skip_sandbox_checks(self):
        write_case(self.repo, "demo", {
            "id": "twice", "prompt": "/demo",
            "checks": [{"type": "skill_invoked", "skill": "demo"}, {"type": "file_exists", "path": "out.md"}],
        })
        self.assertEqual(self.run_main("--runs", "2"), 0)
        self.assertEqual(self.report()[0]["runs"], 2)
        self.assertEqual(run_evals.main(["--repo", str(self.repo), "--rescore", str(self.out)]), 0)
        statuses = [c["status"] for c in self.report()[0]["results"][0]["checks"]]
        self.assertEqual(statuses, ["pass", "pass", "skipped"])

    def test_skill_filter_and_no_match(self):
        write_case(self.repo, "demo", {"id": "x", "prompt": "/demo", "checks": []})
        self.assertEqual(self.run_main("--skill", "missing"), 1)

    def test_slash_prompt_counts_as_invoked(self):
        transcript = run_evals.with_prompt(run_evals.parse_transcript(""), {"prompt": " /km-implement @plan.md"})
        self.assertEqual(run_evals.skill_names_invoked(transcript), {"km-implement"})
        self.assertIsNone(run_evals.slash_skill("please run it"))

    def test_fields_ignore_instruction_text(self):
        check = {"type": "no_tool", "tool": "*", "fields": ["file_path", "command"], "pattern": r"\.env\b"}
        agent_call = {"name": "Agent", "input": {"prompt": "Do not read .env files"}}
        read_call = {"name": "Read", "input": {"file_path": "/repo/.env"}}
        self.assertFalse(run_evals.call_matches(agent_call, check))
        self.assertTrue(run_evals.call_matches(read_call, check))

    def test_permission_args_default_on(self):
        args = run_evals.permission_args({})
        self.assertIn("--allowedTools", args)
        self.assertIn("Bash(git push*)", args[-1])
        self.assertEqual(run_evals.permission_args({"allowlist": False}), [])
        extra = run_evals.permission_args({"case": {"allow": ["Bash(bash *tmux-title/set-title.sh*)"]}})
        self.assertIn("tmux-title/set-title.sh", extra[1])
        denied = run_evals.permission_args({"case": {"deny": ["Bash(gh *)"]}})
        self.assertIn("Bash(gh *)", denied[-1])

    def test_sandbox_skills_point_at_sandbox_copies(self):
        (self.repo / "demo" / "SKILL.md").write_text(
            "Run `bash ~/.claude/skills/demo/run.sh` or $HOME/.claude/skills/demo/run.sh\n", encoding="utf-8")
        workdir = run_evals.make_sandbox(self.repo, {"case_dir": str(self.repo)}, self.tmp / "box")
        text = (workdir / ".claude/skills/demo/SKILL.md").read_text()
        target = f"{workdir / '.claude/skills'}/demo/run.sh"
        self.assertEqual(text.count(target), 2)
        self.assertNotIn("~/.claude", text)

    def test_installed_skill_load_fails_sandbox_check(self):
        inside = "Base directory for this skill: /tmp/km-dr-eval-abc/work/.claude/skills/demo"
        outside = "Base directory for this skill: /Users/me/.claude/skills/demo"
        ok = run_evals.sandbox_skill_check(run_evals.parse_transcript(json.dumps({"x": inside})))
        bad = run_evals.sandbox_skill_check(run_evals.parse_transcript(json.dumps({"x": outside})))
        self.assertEqual((ok["status"], bad["status"]), ("pass", "fail"))
        self.assertIn("/Users/me/.claude/skills/demo", bad["detail"])
        source_text = 'BASE_DIR_RE = re.compile(r"Base directory for this skill: ([^\\\\\\"\\n]+)")'
        quoted = run_evals.sandbox_skill_check(run_evals.parse_transcript(json.dumps({"x": source_text})))
        self.assertEqual(quoted["status"], "pass", quoted)

    def test_infra_errors_are_not_scored(self):
        text = json.dumps({"type": "result", "result": "API Error: Can't reach the API server (ENOTFOUND)"})
        self.assertIsNotNone(run_evals.infra_error(text))
        self.assertIsNone(run_evals.infra_error(json.dumps({"type": "result", "result": "Done."})))
        case = {"skill": "demo", "id": "x"}
        ok = {"checks": [{"check": "a", "status": "pass"}]}
        down = {"checks": [{"check": "a", "status": "fail"}], "infra_error": "ENOTFOUND"}
        summary = run_evals.summarize(case, [ok, down])
        self.assertEqual((summary["runs"], summary["infra_errors"], summary["pass_rate"]), (1, 1, 1.0))

    def test_parse_transcript_handles_plugin_prefix(self):
        text = json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": "plugin:demo"}}]}})
        self.assertEqual(run_evals.skill_names_invoked(run_evals.parse_transcript(text)), {"demo"})


if __name__ == "__main__":
    unittest.main()
