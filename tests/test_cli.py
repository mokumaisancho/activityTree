"""Tests for CLI commands via Click testing runner."""

import os
import tempfile
import shutil
from click.testing import CliRunner

from cli import cli


class TestCLIBase:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.runner = CliRunner()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _init(self):
        return self.runner.invoke(cli, ["init", self.tmpdir])


class TestInit(TestCLIBase):
    def test_init_creates_activitytree_dir(self):
        result = self._init()
        assert result.exit_code == 0
        assert os.path.isdir(os.path.join(self.tmpdir, ".activitytree"))

    def test_init_idempotent(self):
        self._init()
        result = self._init()
        assert result.exit_code == 0


class TestLogTask(TestCLIBase):
    def test_log_task_creates_task(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "task", "Can entropy speed up tasks?", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "task" in result.output.lower()

    def test_log_task_with_session(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "task", "How to optimize TCC?",
            "--session", "sess-abc",
            "--base", self.tmpdir,
        ])
        assert result.exit_code == 0

    def test_log_task_without_init_fails(self):
        result = self.runner.invoke(cli, [
            "log", "task", "Some question", "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestLogBranch(TestCLIBase):
    def test_log_branch_creates_branch(self):
        self._init()
        # Create a task first
        result = self.runner.invoke(cli, [
            "log", "task", "Can X do Y?", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        task_id = result.output.strip().split()[-1]

        result = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id,
            "--reason", "hypothesized small model routing",
            "try small model",
            "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "branch" in result.output.lower()

    def test_log_branch_without_task_fails(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "branch", "--task", "nonexistent",
            "--reason", "because",
            "try something",
            "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestShow(TestCLIBase):
    def test_show_task(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "task", "Can entropy speed up tasks?", "--base", self.tmpdir,
        ])
        task_id = result.output.strip().split()[-1]

        result = self.runner.invoke(cli, [
            "show", task_id, "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "entropy" in result.output

    def test_show_nonexistent_returns_error(self):
        self._init()
        result = self.runner.invoke(cli, [
            "show", "nonexistent-id", "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestDiff(TestCLIBase):
    def test_diff_single_version_shows_nothing(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "task", "Q v1", "--base", self.tmpdir,
        ])
        task_id = result.output.strip().split()[-1]

        result = self.runner.invoke(cli, [
            "diff", task_id, "--base", self.tmpdir,
        ])
        assert result.exit_code == 0

    def test_diff_multiple_versions(self):
        self._init()
        result = self.runner.invoke(cli, [
            "log", "task", "Q v1", "--base", self.tmpdir,
        ])
        task_id = result.output.strip().split()[-1]

        # Update task via log task with same ID
        result = self.runner.invoke(cli, [
            "log", "task", "Q v2", "--task-id", task_id,
            "--status", "closed",
            "--base", self.tmpdir,
        ])

        result = self.runner.invoke(cli, [
            "diff", task_id, "--base", self.tmpdir,
        ])
        assert result.exit_code == 0


class TestDecide(TestCLIBase):
    def test_decide_creates_decision(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", "R", "B desc",
            "--base", self.tmpdir,
        ])
        branch_id = r.output.strip().split()[-1]

        result = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", "shadow data shows 60% routine",
            "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "decision" in result.output.lower()

    def test_decide_without_branch_fails(self):
        self._init()
        result = self.runner.invoke(cli, [
            "decide", "--branch", "nope", "--task", "nope",
            "--reasoning", "R", "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestOutcome(TestCLIBase):
    def test_outcome_creates_outcome(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", "R", "B",
            "--base", self.tmpdir,
        ])
        branch_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", "R", "--base", self.tmpdir,
        ])
        decision_id = r.output.strip().split()[-1]

        result = self.runner.invoke(cli, [
            "outcome", "--decision", decision_id,
            "--result", "dead_end",
            "--evidence", "98% needs API",
            "--learned", "entropy requires model",
            "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "outcome" in result.output.lower()

    def test_outcome_without_decision_fails(self):
        self._init()
        result = self.runner.invoke(cli, [
            "outcome", "--decision", "nope",
            "--result", "dead_end",
            "--evidence", "E", "--learned", "L",
            "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestShowTree(TestCLIBase):
    def _setup_full_tree(self):
        """Create task → branch → decision → outcome."""
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Can entropy speed up tasks?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", "hypothesis", "try small model",
            "--base", self.tmpdir,
        ])
        branch_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", "data shows 60% routine", "--base", self.tmpdir,
        ])
        decision_id = r.output.strip().split()[-1]
        self.runner.invoke(cli, [
            "outcome", "--decision", decision_id,
            "--result", "dead_end", "--evidence", "no speedup",
            "--learned", "entropy needs model", "--base", self.tmpdir,
        ])
        return task_id

    def test_show_tree_renders(self):
        task_id = self._setup_full_tree()
        result = self.runner.invoke(cli, [
            "show", task_id, "--tree", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "entropy" in result.output
        assert "try small model" in result.output

    def test_show_tree_empty_branches(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        result = self.runner.invoke(cli, [
            "show", task_id, "--tree", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "Q?" in result.output


class TestExport(TestCLIBase):
    def _setup_tree(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", "R", "B desc",
            "--base", self.tmpdir,
        ])
        branch_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", "R", "--base", self.tmpdir,
        ])
        decision_id = r.output.strip().split()[-1]
        self.runner.invoke(cli, [
            "outcome", "--decision", decision_id,
            "--result", "dead_end", "--evidence", "E", "--learned", "L",
            "--base", self.tmpdir,
        ])
        return task_id

    def test_export_adr(self):
        task_id = self._setup_tree()
        result = self.runner.invoke(cli, [
            "export", task_id, "--format", "adr", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "# ADR" in result.output
        assert "Q?" in result.output

    def test_export_prov(self):
        task_id = self._setup_tree()
        result = self.runner.invoke(cli, [
            "export", task_id, "--format", "prov", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "@context" in result.output

    def test_export_invalid_format(self):
        task_id = self._setup_tree()
        result = self.runner.invoke(cli, [
            "export", task_id, "--format", "invalid", "--base", self.tmpdir,
        ])
        assert result.exit_code != 0


class TestRecall(TestCLIBase):
    def test_recall_finds_matching_task(self):
        self._init()
        self.runner.invoke(cli, [
            "log", "task", "Can entropy speed up tasks?", "--base", self.tmpdir,
        ])
        result = self.runner.invoke(cli, [
            "recall", "entropy", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "entropy" in result.output.lower()

    def test_recall_no_match(self):
        self._init()
        result = self.runner.invoke(cli, [
            "recall", "nonexistent topic", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "no matching" in result.output.lower() or "0 tasks" in result.output.lower()


class TestCheck(TestCLIBase):
    def _setup_dead_end(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q?", "--base", self.tmpdir])
        task_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", "small model routing", "try small model",
            "--base", self.tmpdir,
        ])
        branch_id = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", "no speedup", "--base", self.tmpdir,
        ])
        decision_id = r.output.strip().split()[-1]
        self.runner.invoke(cli, [
            "outcome", "--decision", decision_id,
            "--result", "dead_end", "--evidence", "no speedup found",
            "--learned", "small model too slow", "--base", self.tmpdir,
        ])

    def test_check_warns_on_dead_end(self):
        self._setup_dead_end()
        result = self.runner.invoke(cli, [
            "check", "small model routing", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "dead_end" in result.output.lower() or "warning" in result.output.lower()

    def test_check_no_warning_for_new_approach(self):
        self._init()
        result = self.runner.invoke(cli, [
            "check", "brand new approach never tried", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "no dead" in result.output.lower() or "clear" in result.output.lower()


class TestQuery(TestCLIBase):
    def _setup_data(self):
        self._init()
        r = self.runner.invoke(cli, ["log", "task", "Q1?", "--base", self.tmpdir])
        t1 = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", t1, "--reason", "R", "B1",
            "--base", self.tmpdir,
        ])
        b1 = r.output.strip().split()[-1]
        r = self.runner.invoke(cli, [
            "decide", "--branch", b1, "--task", t1,
            "--reasoning", "R", "--base", self.tmpdir,
        ])
        d1 = r.output.strip().split()[-1]
        self.runner.invoke(cli, [
            "outcome", "--decision", d1,
            "--result", "dead_end", "--evidence", "E", "--learned", "L",
            "--base", self.tmpdir,
        ])

    def test_query_by_outcome(self):
        self._setup_data()
        result = self.runner.invoke(cli, [
            "query", "--outcome", "dead_end", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "dead_end" in result.output

    def test_query_all(self):
        self._setup_data()
        result = self.runner.invoke(cli, [
            "query", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
