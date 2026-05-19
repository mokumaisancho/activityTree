"""End-to-end smoke test: full flow through _ToolState (MCP server path).

Validates the exact code path Claude Code calls via MCP tools.
"""
import os
import shutil
import tempfile

import pytest

from mcp_server import _ToolState


@pytest.fixture
def state(tmp_path):
    s = _ToolState(str(tmp_path))
    s.init()
    return s


def _extract_id(result: str) -> str:
    """Extract UUID from 'task: <uuid>' or 'branch: <uuid>' etc."""
    return result.split(": ", 1)[1].strip()


class TestE2EFullFlow:
    """Simulate a real conversation: task → branch → decide → outcome → recall → check."""

    def test_full_lifecycle(self, state):
        # 1. Log a task
        r = state.log_task("Can entropy probing accelerate task execution?")
        task_id = _extract_id(r)

        # 2. Check HEAD points to it
        h = state.head()
        assert task_id[:8] in h

        # 3. Log a branch
        r = state.log_branch("try small model routing", "entropy might guide model selection")
        branch_id = _extract_id(r)

        # 4. Decide
        r = state.decide(branch_id, _extract_id(state.head().split("\n")[0].split("...")[0].strip()), "no speedup found")
        decision_id = _extract_id(r)

        # 5. Record outcome as dead end
        r = state.outcome(decision_id, "dead_end", "entropy requires model user doesn't want", "entropy probing not viable for small models")
        assert "outcome:" in r

        # 6. Show tree
        tree = state.show(task_id, tree=True)
        assert "try small model routing" in tree
        assert "dead_end" in tree

        # 7. Recall by paraphrase (semantic)
        matches = state.recall("speed up tasks using entropy", semantic=True)
        assert "entropy" in matches.lower() or task_id[:8] in matches

        # 8. Check dead ends
        warning = state.check("use entropy for model selection", semantic=True)
        assert "dead-end" in warning.lower()

    def test_stage_confirm_flow(self, state):
        # Stage a candidate
        r = state.stage("How to optimize build pipeline?")
        assert "Staged" in r

        # Check pending
        p = state.pending()
        assert "optimize build" in p

        # Confirm
        r = state.confirm()
        task_id = _extract_id(r)

        # HEAD should now point to it
        h = state.head()
        assert "optimize build" in h

        # Pending should be empty
        p = state.pending()
        assert "No pending" in p

    def test_stage_reject_flow(self, state):
        state.stage("Some question")
        r = state.reject()
        assert "rejected" in r

        p = state.pending()
        assert "No pending" in p

    def test_export_adr(self, state):
        r = state.log_task("Should we use Redis?")
        task_id = _extract_id(r)
        r = state.log_branch("try Redis caching", "fast key-value store")
        branch_id = _extract_id(r)
        r = state.decide(branch_id, task_id, "Redis is overkill")
        decision_id = _extract_id(r)
        state.outcome(decision_id, "dead_end", "Redis needs server", "Use dict for single-process")

        adr = state.export(task_id, "adr")
        assert "ADR" in adr
        assert "Redis" in adr
        assert "dead_end" in adr

    def test_multi_task_head_tracking(self, state):
        # Task 1
        r1 = state.log_task("First task", status="open")
        id1 = _extract_id(r1)
        h = state.head()
        assert id1[:8] in h

        # Close task 1, open task 2
        state.log_task("First task", task_id=id1, status="closed")
        r2 = state.log_task("Second task", status="open")
        id2 = _extract_id(r2)
        h = state.head()
        assert id2[:8] in h
        assert id1[:8] not in h

    def test_remember_across_state_instances(self, tmp_path):
        """Verify persistence: new _ToolState reads existing store."""
        s1 = _ToolState(str(tmp_path))
        s1.init()
        r = s1.log_task("Persistent question")
        task_id = _extract_id(r)

        # New instance, same path
        s2 = _ToolState(str(tmp_path))
        h = s2.head()
        assert task_id[:8] in h

        matches = s2.recall("Persistent")
        assert task_id[:8] in matches
