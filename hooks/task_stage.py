#!/usr/bin/env python3
"""Hook: task staging for LLM confirmation.

Instead of auto-creating tasks (44% accuracy), stages candidates
for the LLM to confirm with the user. The LLM asks:
"Is this a new task or continuation of the current one?"

Flow:
  1. Hook detects potential task in user message
  2. Writes candidate to staged.json (does NOT create task)
  3. Outputs staged info so LLM can ask user
  4. LLM calls `atree confirm` or `atree reject` based on user response
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from store import ActivityStore, save_last_base

QUESTION_PATTERN = re.compile(
    r"\b(can|how|why|evaluate|investigate|should|what|which|where|when|"
    r"is|does|are|do|will|would|could|find|check|fix|build|add|design|"
    r"create|implement|identify|optimize|refactor|test|analyze)\b",
    re.IGNORECASE,
)

MIN_LENGTH = 10


def main():
    event = json.loads(sys.stdin.read())

    # Claude Code UserPromptSubmit sends {"message": "...", "session_id": "..."}
    message = event.get("message", event.get("prompt", "")).strip()
    if not message or len(message) < MIN_LENGTH:
        return

    if not QUESTION_PATTERN.search(message):
        return

    base = os.environ.get("ACTIVITYTREE_BASE", ".")
    from store import resolve_base
    base = resolve_base(base)
    store = ActivityStore(base)
    if not os.path.isdir(store.repo_path):
        store.init()
    else:
        store.init()

    save_last_base(base)

    staged = store.stage_task(
        question=message,
        session_id=os.environ.get("CLAUDE_SESSION_ID", ""),
    )

    output = {"staged": True, "question": message[:60]}
    if staged.get("current_head"):
        output["current_head"] = staged["current_head"]

    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
