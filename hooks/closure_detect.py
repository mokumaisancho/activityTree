#!/usr/bin/env python3
"""Hook: closure detection from conversation patterns.

Detects task closure when user signals they're done with the current task.
Patterns: "done", "no", "next", "move on", "that's all", "stop".
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from store import ActivityStore

CLOSURE_PATTERNS = re.compile(
    r"\b(done with|that's all|stop|let's move on|next topic|moving on|"
    r"^no\b|^\s*done\s*$|^\s*next\s*$)\b",
    re.IGNORECASE | re.MULTILINE,
)


def main():
    event = json.loads(sys.stdin.read())

    if event.get("type") != "UserPromptSubmit":
        return

    message = event.get("message", "").strip()
    if not CLOSURE_PATTERNS.search(message):
        return

    base = os.environ.get("ACTIVITYTREE_BASE", ".")
    store = ActivityStore(base)
    if not os.path.isdir(store.repo_path):
        return
    store.init()

    # Close all open tasks
    tasks = store.list_tasks()
    closed = []
    for t in tasks:
        if t.status == "open":
            t.status = "closed"
            store.write_task(t)
            closed.append(t.id)

    if closed:
        json.dump({"closed_tasks": closed}, sys.stdout)


if __name__ == "__main__":
    main()
