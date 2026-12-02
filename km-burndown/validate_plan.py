#!/usr/bin/env python3
"""Validate the machine-checkable block of a /km-burndown plan.

The plan is Markdown. Exactly one fenced block tagged ``json km-plan`` holds
the km-plan/v1 contract that /km-implement and /km-drive consume.

Usage:
    validate_plan.py PLAN.md [--sha256 EXPECTED]

Prints one line: ``OK <status> sha256=<hash> ready=<ids> held=<ids>``.
On failure prints one ``ERROR`` line per problem and exits 1.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = "km-plan/v1"
STATUSES = {"ready", "provisional", "complete"}
CRITERION_STATES = {
    "proven",
    "partial",
    "not_started",
    "blocked",
    "unverified",
}
DEFAULT_FILE_BUDGET = 3
BLOCK_RE = re.compile(r"^```json km-plan[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)


def extract_block(text: str) -> dict[str, Any]:
    blocks = BLOCK_RE.findall(text)
    if len(blocks) != 1:
        raise ValueError(
            f"expected exactly one ```json km-plan block, found {len(blocks)}"
        )
    try:
        data = json.loads(blocks[0])
    except json.JSONDecodeError as error:
        raise ValueError(f"km-plan block is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("km-plan block must be a JSON object")
    return data


def string_list(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def check_header(plan: dict[str, Any], errors: list[str]) -> None:
    if plan.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA}")
    if plan.get("status") not in STATUSES:
        errors.append(f"status must be one of {sorted(STATUSES)}")
    for key in ("ticket", "repo"):
        if not isinstance(plan.get(key), dict):
            errors.append(f"{key} must be an object")
    repo = plan.get("repo") if isinstance(plan.get("repo"), dict) else {}
    for key in ("slug", "default_branch", "base_sha"):
        if not isinstance(repo.get(key), str) or not repo[key]:
            errors.append(f"repo.{key} is required")
    ticket = plan.get("ticket") if isinstance(plan.get("ticket"), dict) else {}
    for key in ("url", "updated_at"):
        if not isinstance(ticket.get(key), str) or not ticket[key]:
            errors.append(f"ticket.{key} is required")
    if not isinstance(plan.get("as_of"), str) or not plan["as_of"]:
        errors.append("as_of is required")


def check_criteria(plan: dict[str, Any], errors: list[str]) -> dict[str, str]:
    states: dict[str, str] = {}
    criteria = plan.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("criteria must be a non-empty list")
        return states
    for item in criteria:
        if not isinstance(item, dict):
            errors.append("each criterion must be an object")
            continue
        cid = item.get("id")
        if not isinstance(cid, str) or not cid:
            errors.append("criterion id is required")
            continue
        if cid in states:
            errors.append(f"duplicate criterion id {cid}")
        state = item.get("state")
        if state not in CRITERION_STATES:
            errors.append(f"{cid}: state must be one of {sorted(CRITERION_STATES)}")
            continue
        states[cid] = state
        if state == "proven" and not item.get("evidence"):
            errors.append(f"{cid}: proven requires evidence")
    return states


def later_ids(plan: dict[str, Any]) -> set[str]:
    later = plan.get("later", [])
    return {i["id"] for i in later if isinstance(i, dict) and i.get("id")} if isinstance(later, list) else set()


def check_holds(plan: dict[str, Any], slice_ids: set[str], errors: list[str]) -> dict[str, set[str]]:
    """Holds may block slices or later items; only slice blocks affect `ready`."""
    targets = slice_ids | later_ids(plan)
    blocked_by: dict[str, set[str]] = {}
    holds = plan.get("holds", [])
    if not isinstance(holds, list):
        errors.append("holds must be a list")
        return blocked_by
    for hold in holds:
        if not isinstance(hold, dict):
            errors.append("each hold must be an object")
            continue
        hid = hold.get("id")
        if not isinstance(hid, str) or not hid:
            errors.append("hold id is required")
            continue
        if not hold.get("owner") or not hold.get("text"):
            errors.append(f"{hid}: owner and text are required")
        blocks = hold.get("blocks")
        if not string_list(blocks) or not blocks:
            errors.append(f"{hid}: blocks must list slice or later ids")
            continue
        for sid in blocks:
            if sid not in targets:
                errors.append(f"{hid}: blocks unknown slice or later item {sid}")
            blocked_by.setdefault(sid, set()).add(hid)
    return blocked_by


def approved_exception(value: Any) -> bool:
    """An approved exception names who approved it and where (not 'pending')."""
    if not isinstance(value, dict):
        return False
    return all(isinstance(value.get(k), str) and value[k].strip() for k in ("approved_by", "source"))


def check_slice(item: Any, budget: int, errors: list[str]) -> str | None:
    if not isinstance(item, dict):
        errors.append("each slice must be an object")
        return None
    sid = item.get("id")
    if not isinstance(sid, str) or not sid:
        errors.append("slice id is required")
        return None
    if not string_list(item.get("owns")) or not item["owns"]:
        errors.append(f"{sid}: owns must list criterion ids")
    paths = item.get("paths")
    if not string_list(paths) or not paths:
        errors.append(f"{sid}: paths must list expected changed files")
        paths = []
    if len(set(paths)) != len(paths):
        errors.append(f"{sid}: paths contains duplicates")
    count = item.get("file_count")
    if not isinstance(count, int) or isinstance(count, bool) or count < len(paths):
        errors.append(f"{sid}: file_count must be an int >= len(paths)")
    elif count > budget and not approved_exception(item.get("budget_exception")):
        item["_needs_hold"] = True
    if item.get("depends_on"):
        errors.append(f"{sid}: depends_on must be empty; coalesce slices instead")
    if not string_list(item.get("validation")) or not item["validation"]:
        errors.append(f"{sid}: validation needs at least one exact command")
    if not string_list(item.get("done_when")) or not item["done_when"]:
        errors.append(f"{sid}: done_when needs observable checks")
    if not isinstance(item.get("brief"), str) or not item["brief"].strip():
        errors.append(f"{sid}: brief (self-contained worker instructions) is required")
    return sid


def check_slices(plan: dict[str, Any], states: dict[str, str], errors: list[str]) -> list[dict[str, Any]]:
    budget = plan.get("file_budget", DEFAULT_FILE_BUDGET)
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
        errors.append("file_budget must be a positive int")
        budget = DEFAULT_FILE_BUDGET
    slices = plan.get("slices")
    if not isinstance(slices, list):
        errors.append("slices must be a list")
        return []
    seen: set[str] = set()
    owners: dict[str, str] = {}
    path_owner: dict[str, str] = {}
    for item in slices:
        sid = check_slice(item, budget, errors)
        if sid is None:
            continue
        if sid in seen:
            errors.append(f"duplicate slice id {sid}")
        seen.add(sid)
        for cid in item.get("owns", []) if isinstance(item.get("owns"), list) else []:
            if cid not in states:
                errors.append(f"{sid}: owns unknown criterion {cid}")
            elif states[cid] == "proven":
                errors.append(f"{sid}: owns already-proven criterion {cid}")
            elif cid in owners:
                errors.append(f"{cid}: owned by both {owners[cid]} and {sid}")
            else:
                owners[cid] = sid
        for path in item.get("paths", []) if isinstance(item.get("paths"), list) else []:
            if path in path_owner and path_owner[path] != sid:
                errors.append(
                    f"{path}: planned by both {path_owner[path]} and {sid}; coalesce"
                )
            path_owner.setdefault(path, sid)
    unowned = sorted(
        cid for cid, state in states.items()
        if state != "proven" and cid not in owners and cid not in in_flight_ids(plan)
    )
    for cid in unowned:
        errors.append(f"{cid}: not proven and owned by no slice or in-flight PR")
    return [item for item in slices if isinstance(item, dict) and "id" in item]


def in_flight_ids(plan: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for pr in plan.get("in_flight", []) if isinstance(plan.get("in_flight"), list) else []:
        if isinstance(pr, dict) and string_list(pr.get("owns")):
            ids.update(pr["owns"])
    return ids


def check_later(plan: dict[str, Any], slice_ids: set[str], errors: list[str]) -> None:
    later = plan.get("later", [])
    if not isinstance(later, list):
        errors.append("later must be a list")
        return
    for item in later:
        if not isinstance(item, dict) or not item.get("id") or not item.get("summary"):
            errors.append("each later item needs id and summary")
            continue
        needs = item.get("needs")
        if not string_list(needs) or not needs:
            errors.append(f"{item['id']}: needs must list slice ids")
            continue
        for sid in needs:
            if sid not in slice_ids:
                errors.append(f"{item['id']}: needs unknown slice {sid}")


def check_status(
    plan: dict[str, Any],
    states: dict[str, str],
    slices: list[dict[str, Any]],
    blocked_by: dict[str, set[str]],
    errors: list[str],
) -> None:
    status = plan.get("status")
    all_proven = bool(states) and all(s == "proven" for s in states.values())
    if status == "complete":
        if not all_proven or slices:
            errors.append("complete requires every criterion proven and no slices")
    elif all_proven:
        errors.append("every criterion is proven; status must be complete")
    elif status == "ready":
        if not slices:
            errors.append("ready requires at least one slice")
        if any(sid in blocked_by for sid in (s["id"] for s in slices)):
            errors.append("ready forbids holds on slices; use provisional")


def validate(plan: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    check_header(plan, errors)
    states = check_criteria(plan, errors)
    slices = check_slices(plan, states, errors)
    slice_ids = {s["id"] for s in slices}
    blocked_by = check_holds(plan, slice_ids, errors)
    check_later(plan, slice_ids, errors)
    for item in slices:
        if item.pop("_needs_hold", False) and item["id"] not in blocked_by:
            errors.append(
                f"{item['id']}: over file budget without an approved budget_exception "
                "({approved_by, source}) or a hold blocking it"
            )
    check_status(plan, states, slices, blocked_by, errors)
    ready = [s["id"] for s in slices if s["id"] not in blocked_by]
    held = [s["id"] for s in slices if s["id"] in blocked_by]
    return errors, ready, held


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--sha256", help="expected SHA-256 of the plan file bytes")
    args = parser.parse_args(argv)

    data = args.plan.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if args.sha256 and args.sha256.lower() != digest:
        print(f"ERROR sha256 mismatch: expected {args.sha256} got {digest}")
        return 1
    try:
        plan = extract_block(data.decode("utf-8"))
    except ValueError as error:
        print(f"ERROR {error}")
        return 1
    errors, ready, held = validate(plan)
    for message in errors:
        print(f"ERROR {message}")
    if errors:
        return 1
    print(
        f"OK {plan['status']} sha256={digest} "
        f"ready={','.join(ready) or '-'} held={','.join(held) or '-'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
