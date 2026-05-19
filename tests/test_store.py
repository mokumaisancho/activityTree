"""Tests for git-backed store via GitPython."""

import os
import tempfile
import shutil
from store import ActivityStore
from model import Task, Branch, Decision, Outcome


class TestActivityStore:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_init_creates_repo(self):
        assert os.path.isdir(os.path.join(self.tmpdir, ".activitytree"))

    def test_write_and_read_task(self):
        t = Task(question="Can entropy speed up tasks?", session_id="sess-1")
        commit_sha = self.store.write_task(t)
        assert commit_sha is not None
        assert len(commit_sha) == 40

        restored = self.store.read_task(t.id)
        assert restored is not None
        assert restored.question == t.question
        assert restored.id == t.id

    def test_write_branch(self):
        t = Task(question="Q", session_id="s1")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description="try X", reason="because Y")
        commit_sha = self.store.write_branch(b)
        assert commit_sha is not None

        restored = self.store.read_branch(b.id)
        assert restored is not None
        assert restored.description == b.description
        assert restored.task_id == t.id

    def test_write_decision(self):
        t = Task(question="Q", session_id="s1")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description="B", reason="R")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning="because evidence")
        self.store.write_decision(d)

        restored = self.store.read_decision(d.id)
        assert restored is not None
        assert restored.reasoning == d.reasoning

    def test_write_outcome(self):
        t = Task(question="Q", session_id="s1")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description="B", reason="R")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning="W")
        self.store.write_decision(d)
        o = Outcome(
            decision_id=d.id,
            result="dead_end",
            evidence="98% needs API",
            learned="doesn't transfer",
        )
        self.store.write_outcome(o)

        restored = self.store.read_outcome(o.id)
        assert restored is not None
        assert restored.result == "dead_end"
        assert restored.evidence == "98% needs API"

    def test_commit_history(self):
        t = Task(question="Q", session_id="s1")
        self.store.write_task(t)

        history = self.store.log_task(t.id)
        assert len(history) >= 1
        assert "task" in history[0].message

    def test_diff_between_versions(self):
        t = Task(question="Q v1", session_id="s1")
        self.store.write_task(t)
        t.question = "Q v2"
        t.status = "closed"
        self.store.write_task(t)

        diff = self.store.diff_task(t.id)
        assert diff is not None
        assert "Q v1" in diff or "Q v2" in diff
