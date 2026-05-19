#!/usr/bin/env python3
"""Hook: verification capture from Bash tool output.

Captures summaries from ruff, pytest, mypy, black output.
Stores as Outcome evidence linked to the most recent decision.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from store import ActivityStore
from model import Outcome

VERIFICATION_PATTERN = re.compile(
    r"(ruff|pytest|mypy|black|pylint|flake8|mypy|isort)",
    re.IGNORECASE,
)


def _summarize(output: str) -> str:
    """Extract key summary from verification output."""
    lines = output.strip().split("\n")
    summary_parts = []

    # pytest summary
    for line in lines:
        if "passed" in line or "failed" in line or "error" in line:
            summary_parts.append(line.strip()[:100])
            break

    # ruff/mypy error count
    if "error" in output.lower() or "warning" in output.lower():
        count = len([ln for ln in lines if re.match(r"^[^:]+:\d+:\d+: ", ln)])
        if count:
            summary_parts.append(f"{count} issue(s)")

    return " | ".join(summary_parts) if summary_parts else output[:120]


def main():
    event = json.loads(sys.stdin.read())

    # Claude Code PostToolUse sends {"tool_name": "...", "tool_output": "..."}
    tool_name = event.get("tool_name", event.get("tool", ""))
    if tool_name != "Bash":
        return

    output = event.get("tool_output", event.get("output", ""))
    if not output or not VERIFICATION_PATTERN.search(output):
        return

    base = os.environ.get("ACTIVITYTREE_BASE", ".")
    from store import resolve_base
    base = resolve_base(base)
    store = ActivityStore(base)
    if not os.path.isdir(store.repo_path):
        return
    store.init()

    # Find most recent decision under the current HEAD task
    head = store.get_head()
    if not head:
        return
    decisions = store.list_decisions(task_id=head.id)
    if not decisions:
        return

    latest_decision = decisions[-1]
    summary = _summarize(output)

    o = Outcome(
        decision_id=latest_decision.id,
        result="verified",
        evidence=summary,
        learned="auto-captured from verification output",
    )
    store.write_outcome(o)

    json.dump({"outcome_id": o.id, "summary": summary[:80]}, sys.stdout)


if __name__ == "__main__":
    main()
