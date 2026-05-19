"""Tests for activityTree MCP server.

The MCP server wraps the store/CLI as callable tools.
Tests verify the tool functions work correctly (not MCP transport).
"""

import os
import tempfile
import shutil

from mcp_server import _ToolState


class TestMCPServerSetup:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.state = _ToolState(self.tmpdir)

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)


class TestInitTool(TestMCPServerSetup):
    def test_init_creates_store(self):
        result = self.state.init()
        assert "Initialized" in result
        assert os.path.isdir(os.path.join(self.tmpdir, ".activitytree"))


class TestTaskLifecycle(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()

    def test_log_task_creates_and_returns_id(self):
        result = self.state.log_task("Can entropy speed up tasks?")
        assert "task:" in result
        task_id = result.split(":")[-1].strip()
        assert len(task_id) == 36  # UUID

    def test_log_task_sets_head(self):
        self.state.log_task("Task A?")
        head = self.state.head()
        assert "Task A" in head

    def test_show_task(self):
        self.state.log_task("What causes latency?")
        head_id = self.state._store.get_head().id
        result = self.state.show(head_id)
        assert "latency" in result


class TestBranchDecideOutcome(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()
        self.state.log_task("Q?")

    def test_log_branch(self):
        self.state._store.get_head()
        result = self.state.log_branch("try approach X", "hypothesized X works")
        assert "branch:" in result

    def test_decide(self):
        head = self.state._store.get_head()
        br = self.state.log_branch("try X", "reason")
        branch_id = br.split(":")[-1].strip()
        result = self.state.decide(branch_id, head.id, "evidence supports X")
        assert "decision:" in result

    def test_outcome(self):
        head = self.state._store.get_head()
        br = self.state.log_branch("try X", "reason")
        branch_id = br.split(":")[-1].strip()
        dr = self.state.decide(branch_id, head.id, "reasoning")
        decision_id = dr.split(":")[-1].strip()
        result = self.state.outcome(decision_id, "dead_end", "no speedup", "X doesn't work")
        assert "outcome:" in result


class TestConfirmationFlow(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()

    def test_stage_and_confirm(self):
        self.state.stage("Is this a new task?")
        pending = self.state.pending()
        assert "new task" in pending
        result = self.state.confirm()
        assert "task:" in result
        tasks = self.state._store.list_tasks()
        assert len(tasks) == 1

    def test_stage_and_reject(self):
        self.state.stage("Not a task")
        self.state.reject()
        pending = self.state.pending()
        assert "No pending" in pending
        tasks = self.state._store.list_tasks()
        assert len(tasks) == 0

    def test_pending_empty(self):
        result = self.state.pending()
        assert "No pending" in result


class TestHeadManagement(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()

    def test_head_empty(self):
        result = self.state.head()
        assert "No active" in result

    def test_head_after_task(self):
        self.state.log_task("Active task?")
        result = self.state.head()
        assert "Active task" in result

    def test_head_clear(self):
        self.state.log_task("Task?")
        result = self.state.head_clear()
        assert "cleared" in result
        assert "No active" in self.state.head()


class TestRecallAndCheck(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()

    def test_recall_finds_task(self):
        self.state.log_task("Can entropy speed up tasks?")
        result = self.state.recall("entropy")
        assert "entropy" in result.lower()

    def test_recall_no_match(self):
        result = self.state.recall("nonexistent")
        assert "No matching" in result or "0" in result

    def test_check_dead_end(self):
        self.state.log_task("Q?")
        head = self.state._store.get_head()
        br = self.state.log_branch("try X", "small model routing")
        branch_id = br.split(":")[-1].strip()
        dr = self.state.decide(branch_id, head.id, "no good")
        decision_id = dr.split(":")[-1].strip()
        self.state.outcome(decision_id, "dead_end", "no speedup", "X fails")

        result = self.state.check("small model routing")
        assert "dead_end" in result.lower() or "WARNING" in result

    def test_check_clear(self):
        result = self.state.check("brand new approach")
        assert "clear" in result.lower() or "No dead" in result


class TestShowTree(TestMCPServerSetup):
    def setup_method(self):
        super().setup_method()
        self.state.init()

    def test_show_tree(self):
        self.state.log_task("Can X do Y?")
        head = self.state._store.get_head()
        br = self.state.log_branch("try A", "reason A")
        branch_id = br.split(":")[-1].strip()
        dr = self.state.decide(branch_id, head.id, "chose A")
        decision_id = dr.split(":")[-1].strip()
        self.state.outcome(decision_id, "taken", "works", "A is correct")

        result = self.state.show(head.id, tree=True)
        assert "try A" in result
        assert "taken" in result
