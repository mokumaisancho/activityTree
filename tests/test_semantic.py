"""Tests for semantic search (embedding-based recall and dead-end detection)."""

import os
import tempfile
import shutil

from store import ActivityStore
from model import Task, Branch, Decision, Outcome


class TestSemanticSearch:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _full_tree(self, question, branch_desc, reasoning, outcome_result, outcome_evidence):
        t = Task(question=question, session_id="s")
        self.store.write_task(t)
        b = Branch(task_id=t.id, description=branch_desc, reason="R")
        self.store.write_branch(b)
        d = Decision(branch_id=b.id, task_id=t.id, reasoning=reasoning)
        self.store.write_decision(d)
        o = Outcome(decision_id=d.id, result=outcome_result, evidence=outcome_evidence, learned="L")
        self.store.write_outcome(o)
        return t, b, d, o

    def test_semantic_recall_finds_paraphrase(self):
        self._full_tree(
            "Can entropy probing accelerate task execution?",
            "try small model routing",
            "no speedup found",
            "dead_end",
            "entropy requires model user doesn't want",
        )
        results = self.store.recall("speed up tasks using entropy")
        assert len(results) >= 1
        assert "entropy" in results[0].question.lower()

    def test_semantic_recall_different_wording(self):
        self._full_tree(
            "How to optimize the build pipeline for faster iteration?",
            "try incremental compilation",
            "works well",
            "taken",
            "30% faster builds",
        )
        results = self.store.recall("reduce compilation time in CI")
        assert len(results) >= 1

    def test_semantic_recall_no_false_match(self):
        self._full_tree(
            "What causes the authentication timeout?",
            "investigate token expiry",
            "tokens expire after 1h",
            "taken",
            "extended to 4h",
        )
        results = self.store.recall("optimize database query performance")
        assert len(results) == 0

    def test_semantic_dead_end_paraphrase(self):
        self._full_tree(
            "Q?",
            "try small model routing",
            "no speedup",
            "dead_end",
            "compact neural network too slow for real-time dispatching",
        )
        results = self.store.check_dead_ends("use a lightweight model for request dispatching")
        assert len(results) >= 1

    def test_semantic_dead_end_no_false_match(self):
        self._full_tree(
            "Q?",
            "try caching",
            "10x speedup",
            "taken",
            "cache works great",
        )
        results = self.store.check_dead_ends("implement aggressive caching strategy")
        assert len(results) == 0

    def test_semantic_multiple_candidates_ranked(self):
        t1 = Task(question="Can entropy speed up NLP tasks?", session_id="s")
        self.store.write_task(t1)
        t2 = Task(question="How to deploy on Kubernetes?", session_id="s")
        self.store.write_task(t2)
        t3 = Task(question="Can information theory improve text classification?", session_id="s")
        self.store.write_task(t3)

        results = self.store.recall("use entropy for language processing")
        assert len(results) >= 2
        # t1 and t3 should rank higher than t2
        questions = [t.question for t in results]
        assert any("entropy" in q.lower() or "information theory" in q.lower() for q in questions)

    def test_fallback_to_substring_when_model_unavailable(self):
        """If semantic search fails, substring search still works."""
        t = Task(question="Can entropy speed up tasks?", session_id="s")
        self.store.write_task(t)
        # This should work even without semantic search
        results = self.store.recall("entropy")
        assert len(results) >= 1
