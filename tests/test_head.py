"""Tests for HEAD ref tracking and LLM confirmation flow."""

import json
import os
import tempfile
import shutil
import subprocess
import sys

from click.testing import CliRunner

from cli import cli
from store import ActivityStore
from model import Task


class TestHEADRef:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()
        self.runner = CliRunner()
        self.runner.invoke(cli, ["init", self.tmpdir])

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _log_task(self, question):
        r = self.runner.invoke(cli, ["log", "task", question, "--base", self.tmpdir])
        return r.output.strip().split()[-1]

    def test_head_set_on_task_creation(self):
        task_id = self._log_task("Can X do Y?")
        head = self.store.get_head()
        assert head is not None
        assert head.id == task_id

    def test_head_updates_to_latest_task(self):
        self._log_task("Task 1?")
        t2 = self._log_task("Task 2?")
        head = self.store.get_head()
        assert head.id == t2

    def test_head_set_explicitly(self):
        t1 = self._log_task("Task 1?")
        self._log_task("Task 2?")
        self.store.set_head(t1)
        head = self.store.get_head()
        assert head.id == t1

    def test_head_clear(self):
        self._log_task("Task?")
        self.store.clear_head()
        head = self.store.get_head()
        assert head is None

    def test_head_none_when_no_tasks(self):
        head = self.store.get_head()
        assert head is None

    def test_cli_head_shows_current(self):
        task_id = self._log_task("Active task?")
        result = self.runner.invoke(cli, ["head", "--base", self.tmpdir])
        assert result.exit_code == 0
        assert "Active task" in result.output
        assert task_id[:8] in result.output

    def test_cli_head_set(self):
        t1 = self._log_task("Task 1?")
        self._log_task("Task 2?")
        result = self.runner.invoke(cli, ["head", "--set", t1, "--base", self.tmpdir])
        assert result.exit_code == 0
        head = self.store.get_head()
        assert head.id == t1

    def test_cli_head_clear(self):
        self._log_task("Task?")
        result = self.runner.invoke(cli, ["head", "--clear", "--base", self.tmpdir])
        assert result.exit_code == 0
        head = self.store.get_head()
        assert head is None

    def test_task_creation_sets_head_status_open(self):
        self._log_task("Open task?")
        head = self.store.get_head()
        assert head.status == "open"

    def test_head_updates_when_task_closed(self):
        task_id = self._log_task("Task?")
        # Close it
        self.runner.invoke(cli, [
            "log", "task", "Task?", "--task-id", task_id,
            "--status", "closed", "--base", self.tmpdir,
        ])
        # Head should now be None (no open tasks)
        head = self.store.get_head()
        assert head is None


class TestConfirmationStaging:
    """Test the hook that stages potential tasks for LLM confirmation."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()
        self.runner = CliRunner()
        self.runner.invoke(cli, ["init", self.tmpdir])

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _run_hook(self, event: dict) -> dict:
        script = os.path.join(
            os.path.dirname(__file__), "..", "hooks", "task_stage.py"
        )
        env = os.environ.copy()
        env["ACTIVITYTREE_BASE"] = self.tmpdir
        env["PYTHONPATH"] = os.path.dirname(os.path.dirname(__file__))
        result = subprocess.run(
            [sys.executable, script],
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

    def test_question_staged_not_created(self):
        event = {"type": "UserPromptSubmit", "message": "Can entropy speed up tasks?"}
        result = self._run_hook(event)
        # Should stage the candidate, NOT create a task
        assert "staged" in result
        tasks = self.store.list_tasks()
        assert len(tasks) == 0

    def test_staged_candidate_readable(self):
        event = {"type": "UserPromptSubmit", "message": "How to optimize the pipeline?"}
        self._run_hook(event)
        staged = self.store.get_staged()
        assert staged is not None
        assert "optimize" in staged["question"]

    def test_non_question_not_staged(self):
        event = {"type": "UserPromptSubmit", "message": "I added the tests."}
        self._run_hook(event)
        staged = self.store.get_staged()
        assert staged is None

    def test_short_message_not_staged(self):
        event = {"type": "UserPromptSubmit", "message": "ok"}
        self._run_hook(event)
        staged = self.store.get_staged()
        assert staged is None

    def test_confirm_staged_creates_task(self):
        event = {"type": "UserPromptSubmit", "message": "Why is the build failing?"}
        self._run_hook(event)
        task_id = self.store.confirm_staged()
        assert task_id is not None
        tasks = self.store.list_tasks()
        assert len(tasks) == 1
        assert "build" in tasks[0].question

    def test_confirm_staged_clears(self):
        event = {"type": "UserPromptSubmit", "message": "Can X do Y?"}
        self._run_hook(event)
        self.store.confirm_staged()
        staged = self.store.get_staged()
        assert staged is None

    def test_reject_staged_clears(self):
        event = {"type": "UserPromptSubmit", "message": "Can X do Y?"}
        self._run_hook(event)
        self.store.reject_staged()
        staged = self.store.get_staged()
        assert staged is None
        tasks = self.store.list_tasks()
        assert len(tasks) == 0

    def test_existing_head_in_staged_output(self):
        t = Task(question="Existing task?", session_id="s")
        self.store.write_task(t)
        self.store.set_head(t.id)

        event = {"type": "UserPromptSubmit", "message": "Can we try a different approach?"}
        result = self._run_hook(event)
        # Staged output should reference current HEAD so LLM can ask
        assert "staged" in result
        assert result.get("current_head") == t.id

    def test_cli_confirm(self):
        event = {"type": "UserPromptSubmit", "message": "Evaluate the model performance"}
        self._run_hook(event)
        result = self.runner.invoke(cli, ["confirm", "--base", self.tmpdir])
        assert result.exit_code == 0
        tasks = self.store.list_tasks()
        assert len(tasks) == 1

    def test_cli_reject(self):
        event = {"type": "UserPromptSubmit", "message": "Can we skip this?"}
        self._run_hook(event)
        result = self.runner.invoke(cli, ["reject", "--base", self.tmpdir])
        assert result.exit_code == 0
        tasks = self.store.list_tasks()
        assert len(tasks) == 0

    def test_cli_pending_shows_staged(self):
        event = {"type": "UserPromptSubmit", "message": "What causes the latency?"}
        self._run_hook(event)
        result = self.runner.invoke(cli, ["pending", "--base", self.tmpdir])
        assert result.exit_code == 0
        assert "latency" in result.output
