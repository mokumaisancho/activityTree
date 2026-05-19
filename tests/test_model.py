"""Tests for data model: deterministic serialization for git blob storage."""

import json
from model import Task, Branch, Decision, Outcome


class TestTask:
    def test_create_task(self):
        t = Task(question="Can entropy speed up tasks?")
        assert t.question == "Can entropy speed up tasks?"
        assert t.id is not None
        assert len(t.id) == 36  # UUID format
        assert t.status == "open"
        assert t.session_id is not None
        assert t.created_at is not None

    def test_task_serialization_deterministic(self):
        t = Task(question="Can X do Y?", session_id="sess-1")
        blob1 = t.to_json()
        blob2 = t.to_json()
        assert blob1 == blob2  # same content, same blob

    def test_task_round_trip(self):
        t = Task(question="Investigate Z", session_id="sess-2")
        json_str = t.to_json()
        restored = Task.from_json(json_str)
        assert restored.id == t.id
        assert restored.question == t.question
        assert restored.session_id == t.session_id
        assert restored.status == t.status
        assert restored.created_at == t.created_at

    def test_task_different_content_different_json(self):
        t1 = Task(question="Question A")
        t2 = Task(question="Question B")
        assert t1.to_json() != t2.to_json()

    def test_task_status_transition(self):
        t = Task(question="Q")
        assert t.status == "open"
        t.status = "closed"
        assert t.status == "closed"


class TestBranch:
    def test_create_branch(self):
        b = Branch(
            task_id="task-1",
            description="try small model routing",
            reason="shadow shows 60% repetitive patterns",
        )
        assert b.task_id == "task-1"
        assert b.description == "try small model routing"
        assert b.reason == "shadow shows 60% repetitive patterns"
        assert b.status == "explored"
        assert b.parent_branch_id is None

    def test_branch_round_trip(self):
        b = Branch(
            task_id="t1",
            description="template engine",
            reason="57% context-light tasks",
            parent_branch_id="b0",
        )
        restored = Branch.from_json(b.to_json())
        assert restored.id == b.id
        assert restored.task_id == b.task_id
        assert restored.description == b.description
        assert restored.reason == b.reason
        assert restored.parent_branch_id == b.parent_branch_id

    def test_branch_deterministic(self):
        b = Branch(task_id="t1", description="X", reason="Y")
        assert b.to_json() == b.to_json()


class TestDecision:
    def test_create_decision(self):
        d = Decision(
            branch_id="b1",
            task_id="t1",
            reasoning="shadow data shows 98% needs API",
        )
        assert d.branch_id == "b1"
        assert d.task_id == "t1"
        assert d.reasoning == "shadow data shows 98% needs API"
        assert d.version == 1
        assert d.previous_version_id is None

    def test_decision_versioning(self):
        d1 = Decision(branch_id="b1", task_id="t1", reasoning="v1 reasoning")
        d2 = Decision(
            branch_id="b1",
            task_id="t1",
            reasoning="v2 reasoning updated",
            version=2,
            previous_version_id=d1.id,
        )
        assert d2.version == 2
        assert d2.previous_version_id == d1.id
        assert d1.id != d2.id

    def test_decision_round_trip(self):
        d = Decision(
            branch_id="b1",
            task_id="t1",
            reasoning="why",
            version=3,
            previous_version_id="prev-id",
        )
        restored = Decision.from_json(d.to_json())
        assert restored.id == d.id
        assert restored.reasoning == d.reasoning
        assert restored.version == d.version
        assert restored.previous_version_id == d.previous_version_id


class TestOutcome:
    def test_create_outcome(self):
        o = Outcome(
            decision_id="d1",
            result="dead_end",
            evidence="98% of tasks need API intelligence",
            learned="entropy requires a model user doesn't want",
        )
        assert o.decision_id == "d1"
        assert o.result == "dead_end"
        assert o.evidence == "98% of tasks need API intelligence"
        assert o.learned == "entropy requires a model user doesn't want"

    def test_outcome_results(self):
        for result in ("success", "dead_end", "blocked", "partial"):
            o = Outcome(decision_id="d1", result=result, evidence="", learned="")
            assert o.result == result

    def test_outcome_round_trip(self):
        o = Outcome(
            decision_id="d1",
            result="success",
            evidence="tests pass",
            learned="approach works",
        )
        restored = Outcome.from_json(o.to_json())
        assert restored.id == o.id
        assert restored.result == o.result
        assert restored.evidence == o.evidence
        assert restored.learned == o.learned

    def test_all_nodes_have_type_field(self):
        """Each node must include its type for deserialization."""
        t = Task(question="Q")
        b = Branch(task_id="t", description="D", reason="R")
        d = Decision(branch_id="b", task_id="t", reasoning="W")
        o = Outcome(decision_id="d", result="success", evidence="E", learned="L")

        for json_str in [t.to_json(), b.to_json(), d.to_json(), o.to_json()]:
            data = json.loads(json_str)
            assert "type" in data
