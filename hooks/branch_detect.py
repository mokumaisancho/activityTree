#!/usr/bin/env python3
"""Hook: branch detection from Agent spawns.

When the Agent tool is used, creates a Branch linked to the most recent
open task in the activityTree store.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from store import ActivityStore
from model import Branch


def main():
    event = json.loads(sys.stdin.read())

    if event.get("type") != "PreToolUse":
        return
    if event.get("tool") != "Agent":
        return

    base = os.environ.get("ACTIVITYTREE_BASE", ".")
    store = ActivityStore(base)
    if not os.path.isdir(store.repo_path):
        return
    store.init()

    # Use HEAD ref for association (not last-open-task guess)
    head = store.get_head()
    if not head:
        return

    prompt = event.get("input", {}).get("prompt", event.get("input", {}).get("description", ""))

    b = Branch(
        task_id=head.id,
        description=prompt[:120],
        reason="auto-detected from Agent spawn",
    )
    store.write_branch(b)

    json.dump({"branch_id": b.id, "task_id": head.id}, sys.stdout)


if __name__ == "__main__":
    main()
