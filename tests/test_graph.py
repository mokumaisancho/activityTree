"""Tests for node graph rendering (text and mermaid formats)."""
import os
import shutil
import tempfile

from mcp_server import _ToolState
from model import Task, Branch, Decision, Outcome
from store import ActivityStore


class TestGraphText:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _full_tree(self, result, evidence):
        t = Task(question="Q?", session_id="s")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description="branch desc", reason="why")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning="some reasoning")
        self.store.write_decision(d)
        o = Outcome(decision_id=d.id, result=result, evidence=evidence, learned="lesson")
        self.store.write_outcome(o)
        return t

    def test_text_graph_has_task_box(self):
        t = self._full_tree("taken", "it worked")
        state = _ToolState(self.tmpdir)
        out = state.graph(t.id, "text")
        assert "TASK" in out
        assert "Q?" in out
        assert "open" in out

    def test_text_graph_has_branch_node(self):
        t = self._full_tree("taken", "it worked")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "BRANCH" in out
        assert "branch desc" in out
        assert "why" in out

    def test_text_graph_has_decision_node(self):
        t = self._full_tree("taken", "it worked")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "DECIDE v1" in out
        assert "some reasoning" in out

    def test_text_graph_dead_end(self):
        t = self._full_tree("dead_end", "failed")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "DEAD END" in out
        assert "[X]" in out
        assert "lesson" in out

    def test_text_graph_taken(self):
        t = self._full_tree("taken", "success")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "TAKEN" in out
        assert "[>>]" in out

    def test_text_graph_no_branches(self):
        t = Task(question="Empty?", session_id="s")
        self.store.write_task(t)
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "no branches yet" in out

    def test_text_graph_timestamps(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        assert "2026-" in out  # timestamp present

    def test_text_graph_box_alignment(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "text")
        lines = out.strip().split("\n")
        # All lines with ┌ should have matching └
        opens = [l for l in lines if "┌" in l]
        closes = [l for l in lines if "└" in l]
        assert len(opens) > 0
        assert len(opens) == len(closes)


class TestGraphMermaid:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _full_tree(self, result, evidence):
        t = Task(question="Q?", session_id="s")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description="branch desc", reason="why")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning="reasoning")
        self.store.write_decision(d)
        o = Outcome(decision_id=d.id, result=result, evidence=evidence, learned="lesson")
        self.store.write_outcome(o)
        return t

    def test_mermaid_is_valid_flowchart(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert "flowchart TD" in out
        assert "```" in out

    def test_mermaid_has_task_node(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert f"T{t.id[:8]}" in out
        assert "Q?" in out

    def test_mermaid_dead_end_styled(self):
        t = self._full_tree("dead_end", "failed")
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert ":::dead" in out
        assert "DEAD END" in out

    def test_mermaid_taken_styled(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert ":::taken" in out
        assert "TAKEN" in out

    def test_mermaid_has_class_definitions(self):
        t = self._full_tree("taken", "ok")
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert "classDef taken" in out
        assert "classDef dead" in out
        assert "classDef blocked" in out

    def test_mermaid_no_branches(self):
        t = Task(question="Empty?", session_id="s")
        self.store.write_task(t)
        out = _ToolState(self.tmpdir).graph(t.id, "mermaid")
        assert "flowchart TD" in out
        # Should still have task node, just no branch edges
        assert f"T{t.id[:8]}" in out
