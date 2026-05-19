"""Tests for activityTree hooks.

Hooks are standalone scripts that:
1. Read Claude Code hook event JSON from stdin
2. Parse the relevant fields
3. Call the activityTree store
4. Output result JSON to stdout
"""

import json
import os
import tempfile
import shutil
import subprocess
import sys

from store import ActivityStore
from model import Task


class HookTestBase:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _run_hook(self, script_name: str, event: dict) -> dict:
        """Run a hook script with the given event JSON on stdin."""
        script_path = os.path.join(
            os.path.dirname(__file__), "..", "hooks", script_name
        )
        env = os.environ.copy()
        env["ACTIVITYTREE_BASE"] = self.tmpdir
        env["PYTHONPATH"] = os.path.dirname(os.path.dirname(__file__))
        result = subprocess.run(
            [sys.executable, script_path],
            input=json.dumps(event).encode(),
            capture_output=True,
            env=env,
        )
        if result.returncode != 0:
            return {"error": result.stderr.decode(), "exit_code": result.returncode}
        try:
            return json.loads(result.stdout.decode())
        except json.JSONDecodeError:
            return {"raw": result.stdout.decode()}


class TestTaskDetection(HookTestBase):
    def _event(self, message: str) -> dict:
        return {
            "type": "UserPromptSubmit",
            "message": message,
        }

    def test_question_creates_task(self):
        result = self._run_hook("task_detect.py", self._event("Can entropy speed up tasks?"))
        assert "error" not in result
        tasks = self.store.list_tasks()
        assert len(tasks) == 1
        assert "entropy" in tasks[0].question

    def test_how_question_creates_task(self):
        result = self._run_hook("task_detect.py", self._event("How do we optimize the pipeline?"))
        assert "error" not in result
        tasks = self.store.list_tasks()
        assert len(tasks) == 1

    def test_why_question_creates_task(self):
        result = self._run_hook("task_detect.py", self._event("Why is the build failing?"))
        assert "error" not in result
        tasks = self.store.list_tasks()
        assert len(tasks) == 1

    def test_short_message_ignored(self):
        self._run_hook("task_detect.py", self._event("ok"))
        tasks = self.store.list_tasks()
        assert len(tasks) == 0

    def test_non_question_ignored(self):
        self._run_hook("task_detect.py", self._event("I added the tests."))
        tasks = self.store.list_tasks()
        assert len(tasks) == 0

    def test_evaluate_creates_task(self):
        result = self._run_hook("task_detect.py", self._event("Evaluate the performance of the new model"))
        assert "error" not in result
        tasks = self.store.list_tasks()
        assert len(tasks) == 1


class TestBranchDetection(HookTestBase):
    def _setup_task(self) -> str:
        t = Task(question="Test question?", session_id="test")
        self.store.write_task(t)
        return t.id

    def test_agent_spawn_creates_branch(self):
        task_id = self._setup_task()
        event = {
            "type": "PreToolUse",
            "tool": "Agent",
            "input": {"prompt": "Research entropy probing approaches"},
        }
        self._run_hook("branch_detect.py", event)
        branches = self.store.list_branches(task_id)
        assert len(branches) == 1

    def test_non_agent_tool_ignored(self):
        self._setup_task()
        event = {
            "type": "PreToolUse",
            "tool": "Bash",
            "input": {"command": "echo hello"},
        }
        self._run_hook("branch_detect.py", event)
        branches = self.store.list_branches()
        assert len(branches) == 0


class TestClosureDetection(HookTestBase):
    def _setup_open_task(self) -> str:
        t = Task(question="Open task?", session_id="test")
        self.store.write_task(t)
        return t.id

    def test_explicit_done_closes_task(self):
        task_id = self._setup_open_task()
        event = {
            "type": "UserPromptSubmit",
            "message": "done with that task, let's move on",
        }
        self._run_hook("closure_detect.py", event)
        t = self.store.read_task(task_id)
        assert t.status == "closed"

    def test_no_closes_task(self):
        task_id = self._setup_open_task()
        event = {
            "type": "UserPromptSubmit",
            "message": "NO that doesn't work",
        }
        self._run_hook("closure_detect.py", event)
        t = self.store.read_task(task_id)
        assert t.status == "closed"

    def test_normal_message_doesnt_close(self):
        task_id = self._setup_open_task()
        event = {
            "type": "UserPromptSubmit",
            "message": "What about trying a different approach?",
        }
        self._run_hook("closure_detect.py", event)
        t = self.store.read_task(task_id)
        assert t.status == "open"


class TestVerificationCapture(HookTestBase):
    def _setup_decision(self) -> str:
        t = Task(question="Q?", session_id="s")
        self.store.write_task(t)
        from model import Branch, Decision
        b = Branch(task_id=t.id, description="B", reason="R")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning="R")
        self.store.write_decision(d)
        return d.id

    def test_ruff_pass_captured(self):
        self._setup_decision()
        event = {
            "type": "PostToolUse",
            "tool": "Bash",
            "output": "Checked 5 files, no issues found",
        }
        result = self._run_hook("verification_capture.py", event)
        assert "error" not in result or result.get("exit_code", 0) == 0

    def test_non_bash_ignored(self):
        event = {
            "type": "PostToolUse",
            "tool": "Read",
            "output": "file contents here",
        }
        self._run_hook("verification_capture.py", event)
        outcomes = self.store.list_outcomes()
        assert len(outcomes) == 0
