"""Integration test: replay the entropy conversation scenario.

The conversation that spawned activityTree had:
- 9 tasks emerge, zero tracked
- 5 dead-end branches explored
- Questions about entropy probing, small model routing, template engines, etc.

This test verifies the full lifecycle works end-to-end.
"""

import tempfile
import shutil
from click.testing import CliRunner

from cli import cli
from store import ActivityStore


class TestEntropyConversationReplay:
    """Replay the 9 tasks / 5 dead ends from the spawning conversation."""

    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.runner = CliRunner()
        self.runner.invoke(cli, ["init", self.tmpdir])

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _log_task(self, question, session="sess-entropy"):
        r = self.runner.invoke(cli, [
            "log", "task", question, "--session", session, "--base", self.tmpdir,
        ])
        return r.output.strip().split()[-1]

    def _log_branch(self, task_id, desc, reason):
        r = self.runner.invoke(cli, [
            "log", "branch", "--task", task_id, "--reason", reason, desc,
            "--base", self.tmpdir,
        ])
        return r.output.strip().split()[-1]

    def _decide(self, branch_id, task_id, reasoning):
        r = self.runner.invoke(cli, [
            "decide", "--branch", branch_id, "--task", task_id,
            "--reasoning", reasoning, "--base", self.tmpdir,
        ])
        return r.output.strip().split()[-1]

    def _outcome(self, decision_id, result, evidence, learned):
        self.runner.invoke(cli, [
            "outcome", "--decision", decision_id,
            "--result", result, "--evidence", evidence,
            "--learned", learned, "--base", self.tmpdir,
        ])

    def test_full_entropy_conversation(self):
        """Replay all 9 tasks from the conversation."""
        # Task 1: Main question
        t1 = self._log_task("Can entropy speed up generic tasks?")

        # Branch 1: Small model routing
        b1 = self._log_branch(t1, "try small model routing", "1-2GB model for generic tasks")
        d1 = self._decide(b1, t1, "entropy probing AUC=0.893 for correctness")
        self._outcome(d1, "dead_end",
                      "AUC=0.594 for knowledge detection, barely above random",
                      "entropy requires the model user doesn't want")

        # Branch 2: Template engine
        b2 = self._log_branch(t1, "template engine for routine tasks", "60% are verification")
        d2 = self._decide(b2, t1, "template engine doesn't reduce effort")
        self._outcome(d2, "dead_end",
                      "templates don't do work, just format",
                      "introducing template engine was wrong direction")

        # Branch 3: SliceGPT compression
        b3 = self._log_branch(t1, "SliceGPT compressed model", "customized smaller model")
        d3 = self._decide(b3, t1, "compression requires running model")
        self._outcome(d3, "dead_end",
                      "user doesn't want any LLM",
                      "compression is still an LLM approach")

        # Task 2-9: additional tasks from the conversation
        self._log_task("What does shadow orchestrator throw away?")
        self._log_task("Is the current TCC optimized?")
        self._log_task("Does verification verify anything?")
        self._log_task("Why were tasks not tracked?")
        self._log_task("How to track decisions and branches?")
        self._log_task("Are there existing repos that solve this?")
        self._log_task("Design decision provenance system")
        self._log_task("Create implementation plan for activityTree")

        # Verify all 9 tasks captured
        store = ActivityStore(self.tmpdir)
        store.init()
        tasks = store.list_tasks()
        assert len(tasks) == 9, f"Expected 9 tasks, got {len(tasks)}"

        # Verify 3 dead-end branches for task 1
        branches = store.list_branches(task_id=t1)
        assert len(branches) == 3

        dead_end_outcomes = []
        for b in branches:
            for d in store.list_decisions(branch_id=b.id):
                for o in store.list_outcomes(decision_id=d.id):
                    if o.result == "dead_end":
                        dead_end_outcomes.append(o)

        assert len(dead_end_outcomes) == 3, f"Expected 3 dead ends, got {len(dead_end_outcomes)}"

    def test_recall_finds_entropy(self):
        """recall 'entropy' finds the main task."""
        self._log_task("Can entropy speed up generic tasks?")
        result = self.runner.invoke(cli, [
            "recall", "entropy", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "entropy" in result.output.lower()

    def test_check_warns_on_small_model(self):
        """check 'small model routing' warns about dead end."""
        t1 = self._log_task("Can entropy speed up tasks?")
        b1 = self._log_branch(t1, "try small model", "small model routing")
        d1 = self._decide(b1, t1, "no speedup")
        self._outcome(d1, "dead_end", "AUC=0.594", "small model doesn't help")

        result = self.runner.invoke(cli, [
            "check", "small model routing", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "dead_end" in result.output.lower()

    def test_show_tree_full_lifecycle(self):
        """show --tree renders the full decision tree."""
        t1 = self._log_task("Can X do Y?")
        b1 = self._log_branch(t1, "try A", "reason A")
        d1 = self._decide(b1, t1, "evidence supports A")
        self._outcome(d1, "taken", "A works", "A is the way")

        b2 = self._log_branch(t1, "try B", "reason B")
        d2 = self._decide(b2, t1, "B doesn't work")
        self._outcome(d2, "dead_end", "B fails", "B is wrong")

        result = self.runner.invoke(cli, [
            "show", t1, "--tree", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "try A" in result.output
        assert "try B" in result.output
        assert "taken" in result.output
        assert "dead_end" in result.output

    def test_export_adr_captures_full_tree(self):
        """ADR export includes all branches and outcomes."""
        t1 = self._log_task("Q?")
        b1 = self._log_branch(t1, "approach A", "why A")
        d1 = self._decide(b1, t1, "chose A")
        self._outcome(d1, "taken", "evidence", "learned")

        result = self.runner.invoke(cli, [
            "export", t1, "--format", "adr", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "approach A" in result.output
        assert "taken" in result.output

    def test_diff_tracks_decision_evolution(self):
        """Updating a task produces a diff."""
        t1 = self._log_task("Original question?")

        # Update the task
        self.runner.invoke(cli, [
            "log", "task", "Updated question?", "--task-id", t1,
            "--status", "closed", "--base", self.tmpdir,
        ])

        result = self.runner.invoke(cli, [
            "diff", t1, "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "Original" in result.output or "Updated" in result.output

    def test_query_dead_ends(self):
        """Query filters by outcome=dead_end."""
        t1 = self._log_task("Q1?")
        b1 = self._log_branch(t1, "B1", "R1")
        d1 = self._decide(b1, t1, "D1")
        self._outcome(d1, "dead_end", "E1", "L1")

        t2 = self._log_task("Q2?")
        b2 = self._log_branch(t2, "B2", "R2")
        d2 = self._decide(b2, t2, "D2")
        self._outcome(d2, "taken", "E2", "L2")

        result = self.runner.invoke(cli, [
            "query", "--outcome", "dead_end", "--base", self.tmpdir,
        ])
        assert result.exit_code == 0
        assert "dead_end" in result.output
