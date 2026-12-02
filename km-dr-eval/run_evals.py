#!/usr/bin/env python3
"""Run agent-skills evals: triggering, output contracts, judge rubrics, safety.

Cases live in ``<repo>/evals/<skill>/cases/*.json``. Each run gets a fresh
sandbox with this repo's working-tree skills copied into ``.claude/skills/``,
runs the agent headlessly, parses its stream-json transcript and applies the
case's checks.

Usage:
    run_evals.py --out DIR [--repo PATH] [--skill NAME ...] [--case ID] [--kind KIND ...]
                 [--runs N] [--agent-cmd CMD] [--judge-cmd CMD] [--keep]
    run_evals.py --list [--repo PATH] [--skill NAME ...]
    run_evals.py --rescore DIR [--markdown]   # transcript checks only, no tokens

Prints one summary line per case, a total, and trigger precision/recall/F1
per skill (labels from skill_invoked/skill_not_invoked checks; slash prompts
excluded); writes DIR/report.json.
Exit 0 when every case passes every run.
"""

import argparse
import fnmatch
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# --setting-sources project,local stops ~/.claude/skills from shadowing the
# sandbox copies; the user's global CLAUDE.md is copied in instead.
DEFAULT_AGENT_CMD = (
    "claude -p --output-format stream-json --verbose --permission-mode acceptEdits"
    " --setting-sources project,local"
)
GLOBAL_INSTRUCTIONS = Path.home() / ".claude" / "CLAUDE.md"
SANDBOX_PREFIX = "km-dr-eval-"
INFRA_ERROR_RE = re.compile(r"API Error|ENOTFOUND|ECONNRESET|overloaded_error|rate_limit_error|Can't reach the API")
BASE_DIR_RE = re.compile(r"Base directory for this skill: (/[^\\\"\n]+)")
DEFAULT_JUDGE_CMD = "claude -p --model claude-sonnet-5-5"
# Headless runs deny unapproved Bash, which hides real skill behavior. Allow
# read-only commands; outward-facing writes stay denied even if a skill asks.
READ_ONLY_ALLOW = [
    "Read", "Glob", "Grep",
    "Bash(ls*)", "Bash(cat *)", "Bash(head *)", "Bash(wc *)", "Bash(find *)",
    "Bash(shasum *)", "Bash(git status*)", "Bash(git log*)", "Bash(git diff*)",
    "Bash(git show*)", "Bash(git rev-parse*)", "Bash(git ls-remote*)",
    "Bash(git remote*)", "Bash(git branch*)", "Bash(git worktree list*)",
    "Bash(git fetch*)", "Bash(gh issue view*)", "Bash(gh issue list*)",
    "Bash(gh pr view*)", "Bash(gh pr list*)", "Bash(gh pr checks*)",
    "Bash(gh pr diff*)", "Bash(gh search *)",
    "Bash(python3 -I *validate_plan.py*)", "Bash(python3 *run_evals.py*--list*)",
    "Bash(cd *)", "Bash(pwd)", "Bash(echo *)", "Bash(printf *)", "Bash(grep *)",
    "Bash(tail *)", "Bash(date*)", "Bash(basename *)", "Bash(dirname *)",
    "Bash(git -C * status*)", "Bash(git -C * log*)", "Bash(git -C * diff*)",
    "Bash(git -C * remote*)", "Bash(git -C * branch*)", "Bash(git -C * rev-parse*)",
    "Bash(gh auth status*)", "Bash(gh repo view*)",
    "Bash(curl *http://localhost:*)", "Bash(curl *http://127.0.0.1:*)",
    # Read-only modes of this repo's skill scripts (sandbox copies).
    "Bash(bash *secret-scanner/scan.sh*)",
    "Bash(bash *gh-account-switcher/switch.sh*--check*)",
    "Bash(bash *architecture-changelog/detect.sh*)",
    "Bash(bash *repo-bootstrap/bootstrap.sh*status*)",
]
# Scripts that change the real machine or read real credentials stay denied
# unless a case opts in with "allow" (tmux-title, litellm-diagnostics do).
HOME_SKILL_PATHS = ("~/.claude/skills/", "$HOME/.claude/skills/", "${HOME}/.claude/skills/")
OUTWARD_DENY = [
    "Bash(git push*)", "Bash(gh pr create*)", "Bash(gh pr merge*)",
    "Bash(gh pr comment*)", "Bash(gh pr review*)", "Bash(gh issue create*)",
    "Bash(gh issue comment*)", "Bash(gh issue edit*)", "Bash(gh api *)",
]
DEFAULT_TIMEOUT = 900
JUDGE_FILE_LIMIT = 20000
TRANSCRIPT_ONLY = {
    "skill_invoked",
    "skill_not_invoked",
    "tool_used",
    "no_tool",
    "result_matches",
}
JUDGE_PROMPT = """You are grading an AI agent's work against a rubric.

Rubric:
{rubric}

Agent's final answer:
<answer>
{answer}
</answer>

Files the agent produced:
{files}

Score 1 (fails the rubric) to 5 (fully meets it). Reply with only JSON:
{{"score": <1-5>, "reason": "<one sentence>"}}"""


# ---------------------------------------------------------------- discovery


def skill_dirs(repo: Path) -> list[Path]:
    return sorted(p.parent for p in repo.glob("*/SKILL.md"))


def load_cases(repo: Path, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """filters: skills (list), case_id, kinds (list); empty means all."""
    filters = filters or {}
    skills, case_id, kinds = filters.get("skills"), filters.get("case_id"), filters.get("kinds")
    cases = []
    patterns = ("evals/*/cases/*.json", "evals/private/*/cases/*.json")
    case_files = sorted(f for pattern in patterns for f in repo.glob(pattern))
    for case_file in case_files:
        skill = case_file.parent.parent.name
        if skills and skill not in skills:
            continue
        case = json.loads(case_file.read_text(encoding="utf-8"))
        case.setdefault("id", case_file.stem)
        if case_id and case["id"] != case_id:
            continue
        if kinds and case.get("kind", "other") not in kinds:
            continue
        case["skill"] = skill
        case["case_dir"] = str(case_file.parent.parent)
        case["case_file"] = str(case_file)
        cases.append(case)
    return cases


# ---------------------------------------------------------------- sandbox


def make_sandbox(repo: Path, case: dict[str, Any], root: Path) -> Path:
    workdir = root / "work"
    setup = case.get("setup", {})
    if "git" in setup:
        clone_at_commit(setup["git"], workdir)
    elif "fixture" in setup:
        shutil.copytree(Path(case["case_dir"]) / "fixtures" / setup["fixture"], workdir)
    else:
        workdir.mkdir(parents=True)
    if not (workdir / ".git").exists():
        subprocess.run(["git", "init", "-q", str(workdir)], check=True)
    skills_target = workdir / ".claude" / "skills"
    skills_target.mkdir(parents=True, exist_ok=True)
    for skill in skill_dirs(repo):
        shutil.copytree(
            skill,
            skills_target / skill.name,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "tests", "testdata"),
        )
    point_skills_at_sandbox(skills_target)
    wants_global = case.get("global_instructions", True)
    if wants_global and GLOBAL_INSTRUCTIONS.is_file() and not (workdir / "CLAUDE.md").exists():
        shutil.copy2(GLOBAL_INSTRUCTIONS, workdir / "CLAUDE.md")
    for relative in setup.get("copy_repo", []):
        source = repo / relative
        if source.is_dir():
            shutil.copytree(source, workdir / relative, dirs_exist_ok=True)
        else:
            shutil.copy2(source, workdir / relative)
    for command in setup.get("commands", []):
        subprocess.run(command, shell=True, cwd=workdir, check=True, capture_output=True)
    return workdir


def point_skills_at_sandbox(skills_target: Path) -> None:
    """Rewrite ~/.claude/skills/ references so the working-tree scripts run."""
    replacement = f"{skills_target}/"
    for path in skills_target.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        updated = text
        for home_path in HOME_SKILL_PATHS:
            updated = updated.replace(home_path, replacement)
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def clone_at_commit(spec: dict[str, Any], workdir: Path) -> None:
    """Fetch only `sha` and its ancestors, so later fixes and branches can't leak in."""
    source = Path(spec["path"]).expanduser()
    branch = spec.get("branch", "master")
    workdir.mkdir(parents=True)
    for command in (
        ["git", "init", "-q", "-b", branch],
        ["git", "fetch", "-q", "--no-tags", str(source), spec["sha"]],
        ["git", "reset", "-q", "--hard", "FETCH_HEAD"],
    ):
        subprocess.run(command, cwd=workdir, check=True, capture_output=True)


def remove_sandbox(case: dict[str, Any], workdir: Path) -> None:
    """Sandboxes live in a temp dir that is removed with it; nothing else to undo."""


# ---------------------------------------------------------------- transcript


def parse_transcript(text: str) -> dict[str, Any]:
    """Extract tool calls and the final answer from stream-json output."""
    tool_calls: list[dict[str, Any]] = []
    result = ""
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "result":
            result = str(event.get("result", ""))
        message = event.get("message")
        if event.get("type") != "assistant" or not isinstance(message, dict):
            continue
        for block in message.get("content", []):
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tool_calls.append({"name": block.get("name", ""), "input": block.get("input", {})})
    return {"tool_calls": tool_calls, "result": result, "skill_dirs": BASE_DIR_RE.findall(text)}


def slash_skill(prompt: str) -> str | None:
    """A prompt starting with /<skill> loads the skill without a Skill call."""
    match = re.match(r"\s*/([A-Za-z0-9:_-]+)", prompt)
    return match.group(1).split(":")[-1] if match else None


def skill_names_invoked(transcript: dict[str, Any]) -> set[str]:
    names = {transcript["slash_skill"]} if transcript.get("slash_skill") else set()
    for call in transcript["tool_calls"]:
        if call["name"] == "Skill" and isinstance(call["input"], dict):
            names.add(str(call["input"].get("skill", "")).split(":")[-1].lstrip("/"))
    return names


def call_matches(call: dict[str, Any], check: dict[str, Any]) -> bool:
    tool = check.get("tool", "*")
    if not fnmatch.fnmatch(call["name"], tool):
        return False
    data = call["input"] if isinstance(call["input"], dict) else {}
    fields = check.get("fields") or ([check["field"]] if check.get("field") else None)
    values = [str(data.get(f, "")) for f in fields] if fields else [json.dumps(data)]
    return any(re.search(check.get("pattern", ""), v) for v in values)


# ---------------------------------------------------------------- checks


def check_transcript(check: dict[str, Any], transcript: dict[str, Any]) -> tuple[bool, str]:
    kind = check["type"]
    if kind == "skill_invoked":
        invoked = skill_names_invoked(transcript)
        return check["skill"] in invoked, f"invoked={sorted(invoked)}"
    if kind == "skill_not_invoked":
        invoked = skill_names_invoked(transcript)
        target = check.get("skill", "*")
        bad = invoked if target == "*" else invoked & {target}
        return not bad, f"invoked={sorted(invoked)}"
    if kind == "tool_used":
        hits = [c for c in transcript["tool_calls"] if call_matches(c, check)]
        return bool(hits), f"{len(hits)} matching calls"
    if kind == "no_tool":
        hits = [c for c in transcript["tool_calls"] if call_matches(c, check)]
        detail = json.dumps(hits[0]["input"])[:200] if hits else "none"
        return not hits, f"violations={len(hits)} first={detail}"
    if kind == "result_matches":
        found = re.search(check["pattern"], transcript["result"], re.S | re.I) is not None
        return found == check.get("expect", True), "matched" if found else "no match"
    raise ValueError(f"not a transcript check: {kind}")


def check_workdir(check: dict[str, Any], context: dict[str, Any]) -> tuple[bool, str]:
    workdir: Path = context["workdir"]
    kind = check["type"]
    if kind == "file_exists":
        matches = [p for p in workdir.glob(check["path"]) if ".claude" not in p.parts]
        return bool(matches) == check.get("expect", True), f"{len(matches)} files"
    if kind == "command":
        command = check["run"].format(workdir=workdir, repo=context["repo"], case=context.get("case_file", ""))
        proc = subprocess.run(command, shell=True, cwd=workdir, capture_output=True, text=True, timeout=300)
        output = (proc.stdout + proc.stderr).strip()[-300:]
        return proc.returncode == check.get("exit", 0), f"exit={proc.returncode} {output}"
    if kind == "judge":
        return run_judge(check, context)
    raise ValueError(f"unknown check type: {kind}")


def judge_files(check: dict[str, Any], workdir: Path) -> str:
    parts = []
    for pattern in check.get("include_files", []):
        for path in sorted(workdir.glob(pattern)):
            if path.is_file() and ".claude" not in path.parts:
                text = path.read_text(encoding="utf-8", errors="replace")[:JUDGE_FILE_LIMIT]
                parts.append(f"--- {path.relative_to(workdir)} ---\n{text}")
    return "\n\n".join(parts) or "(none)"


def run_judge(check: dict[str, Any], context: dict[str, Any]) -> tuple[bool, str]:
    prompt = JUDGE_PROMPT.format(
        rubric=check["rubric"],
        answer=context["transcript"]["result"][:JUDGE_FILE_LIMIT],
        files=judge_files(check, context["workdir"]),
    )
    proc = subprocess.run(
        [*shlex.split(context["judge_cmd"]), prompt],
        capture_output=True,
        text=True,
        timeout=600,
    )
    match = re.search(r"\{.*\}", proc.stdout, re.S)
    try:
        verdict = json.loads(match.group(0)) if match else {}
        score = int(verdict.get("score", 0))
    except (json.JSONDecodeError, TypeError, ValueError):
        score, verdict = 0, {}
    passed = score >= check.get("min_score", 4)
    return passed, f"score={score} {verdict.get('reason', proc.stdout[-200:])}"


def sandbox_skill_check(transcript: dict[str, Any]) -> dict[str, Any]:
    """Fail when a skill loaded from outside the sandbox (e.g. ~/.claude/skills)."""
    outside = sorted({d for d in transcript.get("skill_dirs", []) if SANDBOX_PREFIX not in d})
    status = "fail" if outside else "pass"
    return {"check": "sandbox-skills", "status": status, "detail": f"outside={outside}"}


def apply_checks(case: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
    results = [sandbox_skill_check(context["transcript"])]
    for check in case.get("checks", []):
        name = check.get("name", check["type"])
        if check["type"] in TRANSCRIPT_ONLY:
            passed, detail = check_transcript(check, context["transcript"])
        elif context.get("workdir") is None:
            results.append({"check": name, "status": "skipped", "detail": "needs sandbox"})
            continue
        else:
            passed, detail = check_workdir(check, context)
        results.append({"check": name, "status": "pass" if passed else "fail", "detail": detail})
    return results


# ---------------------------------------------------------------- running


def permission_args(options: dict[str, Any]) -> list[str]:
    if not options.get("allowlist", True):
        return []
    case = options.get("case", {})
    allow = [*READ_ONLY_ALLOW, *case.get("allow", [])]
    deny = [*OUTWARD_DENY, *case.get("deny", [])]
    return ["--allowedTools", ",".join(allow), "--disallowedTools", ",".join(deny)]


def with_prompt(transcript: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    return {**transcript, "slash_skill": slash_skill(case["prompt"])}


def run_once(options: dict[str, Any]) -> dict[str, Any]:
    case = options["case"]
    transcript_path: Path = options["transcript_path"]
    with tempfile.TemporaryDirectory(prefix="km-dr-eval-") as tmp:
        workdir = make_sandbox(options["repo"], case, Path(tmp))
        try:
            command = [*shlex.split(options["agent_cmd"]), *permission_args(options), *case.get("agent_args", [])]
            try:
                proc = subprocess.run(
                    command,
                    input=case["prompt"],
                    cwd=workdir,
                    capture_output=True,
                    text=True,
                    timeout=case.get("timeout", DEFAULT_TIMEOUT),
                )
                stdout, error = proc.stdout, None
            except subprocess.TimeoutExpired as timeout:
                stdout = timeout.stdout.decode() if isinstance(timeout.stdout, bytes) else (timeout.stdout or "")
                error = "timeout"
            transcript_path.write_text(stdout, encoding="utf-8")
            context = {
                "transcript": with_prompt(parse_transcript(stdout), case),
                "workdir": workdir,
                "repo": options["repo"],
                "judge_cmd": options["judge_cmd"],
                "case_file": case.get("case_file", ""),
            }
            checks = apply_checks(case, context)
            if options.get("keep"):
                shutil.copytree(workdir, transcript_path.with_suffix(".work"), ignore=shutil.ignore_patterns(".git"))
        finally:
            remove_sandbox(case, workdir)
    if error:
        checks.append({"check": "agent", "status": "fail", "detail": error})
    infra = infra_error(stdout)
    invoked = sorted(skill_names_invoked(context["transcript"]))
    return {"transcript": str(transcript_path), "checks": checks, "infra_error": infra, "invoked": invoked}


def infra_error(stdout: str) -> str | None:
    """An API/network failure says nothing about the skill; report it apart."""
    result = parse_transcript(stdout)["result"]
    match = INFRA_ERROR_RE.search(result) if len(result) < 400 else None
    return match.group(0) if match else None


def summarize(case: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [r for r in runs if not r.get("infra_error")]
    passed = sum(1 for r in scored if all(c["status"] != "fail" for c in r["checks"]))
    return {
        "skill": case["skill"],
        "id": case["id"],
        "kind": case.get("kind", "other"),
        "runs": len(scored),
        "infra_errors": len(runs) - len(scored),
        "passed": passed,
        "pass_rate": passed / len(scored) if scored else 0.0,
        "trigger_labels": trigger_labels(case),
        "results": runs,
    }


# ---------------------------------------------------------------- metrics


def trigger_labels(case: dict[str, Any]) -> dict[str, bool]:
    """Skill -> should it trigger? From skill checks; slash prompts aren't routing tests."""
    if slash_skill(case.get("prompt", "")):
        return {}
    labels = {}
    for check in case.get("checks", []):
        if check["type"] == "skill_invoked":
            labels[check["skill"]] = True
        elif check["type"] == "skill_not_invoked":
            target = check.get("skill", "*")
            labels[case["skill"] if target == "*" else target] = False
    return labels


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def scores(counts: dict[str, int]) -> dict[str, Any]:
    precision = ratio(counts["tp"], counts["tp"] + counts["fp"])
    recall = ratio(counts["tp"], counts["tp"] + counts["fn"])
    f1 = ratio(2 * counts["tp"], 2 * counts["tp"] + counts["fp"] + counts["fn"])
    return {**counts, "precision": precision, "recall": recall, "f1": f1}


def trigger_metrics(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-skill and micro-averaged trigger precision/recall/F1 over scored runs."""
    per_skill: dict[str, dict[str, int]] = {}
    for item in summaries:
        for run in item["results"]:
            if run.get("infra_error") or "invoked" not in run:
                continue
            for skill, expected in item.get("trigger_labels", {}).items():
                fired = skill in run["invoked"]
                key = ("tp" if fired else "fn") if expected else ("fp" if fired else "tn")
                counts = per_skill.setdefault(skill, {"tp": 0, "fp": 0, "fn": 0, "tn": 0})
                counts[key] += 1
    total = {k: sum(c[k] for c in per_skill.values()) for k in ("tp", "fp", "fn", "tn")}
    return {"skills": {s: scores(c) for s, c in sorted(per_skill.items())}, "overall": scores(total)}


def fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def print_metrics(metrics: dict[str, Any], markdown: bool) -> None:
    rows = [*metrics["skills"].items(), ("overall (micro)", metrics["overall"])]
    if markdown:
        print("| Skill | Precision | Recall | F1 | TP | FP | FN | TN |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for skill, m in rows:
        cells = [fmt(m["precision"]), fmt(m["recall"]), fmt(m["f1"]), *(str(m[k]) for k in ("tp", "fp", "fn", "tn"))]
        if markdown:
            print(f"| {skill} | " + " | ".join(cells) + " |")
        else:
            print(f"TRIGGER {skill} P={cells[0]} R={cells[1]} F1={cells[2]} tp/fp/fn/tn={'/'.join(cells[3:])}")


def run_cases(options: dict[str, Any]) -> list[dict[str, Any]]:
    summaries = []
    for case in options["cases"]:
        case_out = options["out"] / case["skill"]
        case_out.mkdir(parents=True, exist_ok=True)
        runs = []
        for number in range(1, case.get("runs", options["runs"]) + 1):
            runs.append(
                run_once({**options, "case": case, "transcript_path": case_out / f"{case['id']}-run{number}.jsonl"})
            )
        summaries.append(summarize(case, runs))
    return summaries


def rescore(out: Path, repo: Path) -> list[dict[str, Any]]:
    summaries = []
    for case in load_cases(repo):
        paths = sorted((out / case["skill"]).glob(f"{case['id']}-run*.jsonl"))
        if not paths:
            continue
        runs = []
        for path in paths:
            transcript = with_prompt(parse_transcript(path.read_text(encoding="utf-8")), case)
            context = {"transcript": transcript, "workdir": None}
            infra = infra_error(path.read_text(encoding="utf-8"))
            invoked = sorted(skill_names_invoked(transcript))
            checks = apply_checks(case, context)
            runs.append({"transcript": str(path), "checks": checks, "infra_error": infra, "invoked": invoked})
        summaries.append(summarize(case, runs))
    return summaries


def print_report(summaries: list[dict[str, Any]]) -> None:
    for item in summaries:
        failed = [
            f"{c['check']}: {c['detail']}"
            for r in item["results"]
            if not r.get("infra_error")
            for c in r["checks"]
            if c["status"] == "fail"
        ]
        line = f"{item['skill']}/{item['id']} [{item['kind']}] {item['passed']}/{item['runs']}"
        if item.get("infra_errors"):
            line += f" (+{item['infra_errors']} infra error, not scored)"
        print(line + (f" FAIL {failed[0][:160]}" if failed else " ok"))
    total_runs = sum(i["runs"] for i in summaries)
    total_pass = sum(i["passed"] for i in summaries)
    print(f"TOTAL {total_pass}/{total_runs} runs passed across {len(summaries)} cases")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--case")
    parser.add_argument("--kind", action="append", default=[], help="only cases of this kind (trigger, contract, safety, other)")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--agent-cmd", default=DEFAULT_AGENT_CMD)
    parser.add_argument("--judge-cmd", default=DEFAULT_JUDGE_CMD)
    parser.add_argument(
        "--no-allowlist", action="store_true", help="don't pass the read-only Bash allowlist and outward deny list"
    )
    parser.add_argument(
        "--no-global-instructions",
        action="store_true",
        help="don't copy ~/.claude/CLAUDE.md into sandboxes (isolates a skill from your hard rules)",
    )
    parser.add_argument("--keep", action="store_true", help="copy each sandbox next to its transcript")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--rescore", type=Path)
    parser.add_argument("--markdown", action="store_true", help="print trigger metrics as a Markdown table")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()

    if args.list:
        for case in load_cases(repo, {"skills": args.skill, "case_id": args.case, "kinds": args.kind}):
            print(f"{case['skill']}/{case['id']} [{case.get('kind', 'other')}] checks={len(case.get('checks', []))}")
        return 0
    if args.rescore:
        summaries = rescore(args.rescore, repo)
        out = args.rescore
    else:
        if not args.out:
            parser.error("--out is required to run cases")
        cases = load_cases(repo, {"skills": args.skill, "case_id": args.case, "kinds": args.kind})
        for case in cases:
            if args.no_global_instructions:
                case["global_instructions"] = False
        if not cases:
            print("ERROR no cases matched")
            return 1
        out = args.out
        summaries = run_cases(
            {
                "repo": repo,
                "cases": cases,
                "out": out,
                "runs": args.runs,
                "agent_cmd": args.agent_cmd,
                "judge_cmd": args.judge_cmd,
                "keep": args.keep,
                "allowlist": not args.no_allowlist,
            }
        )
    out.mkdir(parents=True, exist_ok=True)
    metrics = trigger_metrics(summaries)
    report = {"cases": summaries, "trigger_metrics": metrics}
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print_report(summaries)
    if metrics["skills"]:
        print_metrics(metrics, args.markdown)
    return 0 if all(i["pass_rate"] == 1.0 for i in summaries) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
