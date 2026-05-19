#!/usr/bin/env python3
"""Hook: task detection from UserPromptSubmit.

Reads event JSON from stdin. If the user message contains a question pattern
and is >= 10 characters, creates a Task in the activityTree store.

Question patterns: starts with or contains "can|how|why|evaluate|investigate|is X"
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from store import ActivityStore
from model import Task

QUESTION_PATTERN = re.compile(
    r"\b(can|how|why|evaluate|investigate|should|what|which|where|when)\b",
    re.IGNORECASE,
)

MIN_LENGTH = 10


def main():
    event = json.loads(sys.stdin.read())

    if event.get("type") != "UserPromptSubmit":
        return

    message = event.get("message", "").strip()
    if len(message) < MIN_LENGTH:
        return

    if not QUESTION_PATTERN.search(message):
        return

    base = os.environ.get("ACTIVITYTREE_BASE", ".")
    store = ActivityStore(base)
    if not os.path.isdir(store.repo_path):
        store.init()
    else:
        store.init()

    t = Task(question=message, session_id=os.environ.get("CLAUDE_SESSION_ID", ""))
    store.write_task(t)

    json.dump({"task_id": t.id, "question": message[:60]}, sys.stdout)


if __name__ == "__main__":
    main()
