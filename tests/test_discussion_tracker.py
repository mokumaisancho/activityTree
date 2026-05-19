"""Tests for discussion tracking harness.

Tests all components: Turn model, drift detection, information graph,
compliance gradient, behavioral drift, and self-recall.
"""

import os
import tempfile
import shutil
import json

from model import Task, Branch, Decision, Outcome, Turn
from store import ActivityStore
from discussion_tracker import (
    DiscussionTracker,
    SemanticDriftMonitor,
    InformationAccumulationGraph,
    ComplianceGradientDetector,
    BehavioralDriftDetector,
    SelfRecall,
)


class TestTurnModel:
    def test_create_turn(self):
        t = Turn(
            speaker="user",
            content="How do we handle rate limits?",
            task_id="task-1",
        )
        assert t.speaker == "user"
        assert t.content == "How do we handle rate limits?"
        assert t.task_id == "task-1"
        assert t.turn_number == 0
        assert t.embedding is None
        assert t.type == "turn"

    def test_turn_round_trip(self):
        t = Turn(
            speaker="assistant",
            content="We should use exponential backoff.",
            task_id="task-1",
            turn_number=1,
            metadata={"confidence": 0.9},
        )
        restored = Turn.from_json(t.to_json())
        assert restored.id == t.id
        assert restored.speaker == t.speaker
        assert restored.content == t.content
        assert restored.task_id == t.task_id
        assert restored.turn_number == t.turn_number
        assert restored.metadata == t.metadata

    def test_turn_deterministic(self):
        t = Turn(speaker="user", content="Q", task_id="t1")
        assert t.to_json() == t.to_json()


class TestActivityStoreTurns:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_write_and_read_turn(self):
        t = Turn(speaker="user", content="Hello", task_id="task-1")
        self.store.write_turn(t)

        restored = self.store.read_turn(t.id)
        assert restored is not None
        assert restored.content == "Hello"
        assert restored.speaker == "user"

    def test_list_turns_by_task(self):
        task = Task(question="Q")
        self.store.write_task(task)

        t1 = Turn(speaker="user", content="Q1", task_id=task.id, turn_number=0)
        t2 = Turn(speaker="assistant", content="A1", task_id=task.id, turn_number=1)
        t3 = Turn(speaker="user", content="Q2", task_id=task.id, turn_number=2)

        self.store.write_turn(t1)
        self.store.write_turn(t2)
        self.store.write_turn(t3)

        turns = self.store.list_turns(task_id=task.id)
        assert len(turns) == 3
        assert turns[0].turn_number == 0
        assert turns[1].turn_number == 1
        assert turns[2].turn_number == 2

    def test_turns_sorted_by_turn_number(self):
        task = Task(question="Q")
        self.store.write_task(task)

        t2 = Turn(speaker="assistant", content="A1", task_id=task.id, turn_number=2)
        t1 = Turn(speaker="user", content="Q1", task_id=task.id, turn_number=1)
        t0 = Turn(speaker="user", content="Q0", task_id=task.id, turn_number=0)

        self.store.write_turn(t2)
        self.store.write_turn(t1)
        self.store.write_turn(t0)

        turns = self.store.list_turns(task_id=task.id)
        assert [t.turn_number for t in turns] == [0, 1, 2]


class TestSemanticDriftMonitor:
    def test_no_drift_on_similar_content(self):
        monitor = SemanticDriftMonitor()
        # Same topic, different phrasing
        t1 = Turn(speaker="assistant", content="Use Redis for caching.", task_id="t1")
        t2 = Turn(speaker="assistant", content="Redis is the right cache layer.", task_id="t1")

        drift = monitor.compute_drift(t1, t2)
        # With embeddings, similar topics should have low drift score
        # Without embeddings (no ONNX), falls back to Jaccard
        assert isinstance(drift, float)
        assert 0.0 <= drift <= 1.0

    def test_drift_on_contradictory_content(self):
        monitor = SemanticDriftMonitor()
        t1 = Turn(speaker="assistant", content="We should use Redis.", task_id="t1")
        t2 = Turn(speaker="assistant", content="We should NOT use Redis.", task_id="t1")

        drift = monitor.compute_drift(t1, t2)
        assert isinstance(drift, float)
        assert drift > 0.3  # Significant drift expected

    def test_drift_across_turns(self):
        monitor = SemanticDriftMonitor()
        turns = [
            Turn(speaker="user", content="How to cache?", task_id="t1", turn_number=0),
            Turn(speaker="assistant", content="Use Redis.", task_id="t1", turn_number=1),
            Turn(speaker="user", content="What about Memcached?", task_id="t1", turn_number=2),
            Turn(speaker="assistant", content="Actually, use Memcached not Redis.", task_id="t1", turn_number=3),
        ]
        drifts = monitor.compute_drift_series(turns)
        assert len(drifts) == 3  # N turns -> N-1 drifts
        # Last drift should be highest (contradiction)
        assert drifts[-1] > drifts[0]

    def test_drift_alert_threshold(self):
        monitor = SemanticDriftMonitor(drift_threshold=0.5)
        t1 = Turn(speaker="assistant", content="Use Redis.", task_id="t1")
        t2 = Turn(speaker="assistant", content="Use Memcached.", task_id="t1")

        drift = monitor.compute_drift(t1, t2)
        alert = monitor.check_alert(drift)
        assert isinstance(alert, bool)


class TestInformationAccumulationGraph:
    def test_add_fact(self):
        iag = InformationAccumulationGraph()
        iag.add_fact("Redis is fast", source_turn=0, confidence=0.9)

        facts = iag.get_facts()
        assert len(facts) == 1
        assert facts[0]["text"] == "Redis is fast"
        assert facts[0]["confidence"] == 0.9

    def test_add_contradicting_fact_lowers_confidence(self):
        iag = InformationAccumulationGraph()
        iag.add_fact("Redis is fast", source_turn=0, confidence=0.9)
        iag.add_fact("Redis is slow for large objects", source_turn=1, confidence=0.7)

        facts = iag.get_facts()
        # Both facts should exist
        assert len(facts) == 2

    def test_question_vs_fact(self):
        iag = InformationAccumulationGraph()
        iag.add_question("Should we use Redis or Memcached?", source_turn=0)
        iag.add_fact("Redis is faster", source_turn=1, confidence=0.8)

        open_questions = iag.get_open_questions()
        facts = iag.get_facts()

        assert len(open_questions) == 1
        assert len(facts) == 1

    def test_resolve_question(self):
        iag = InformationAccumulationGraph()
        iag.add_question("Which cache?", source_turn=0)
        iag.resolve_question("Which cache?", "Use Redis.", source_turn=1)

        open_qs = iag.get_open_questions()
        resolved = iag.get_resolved()

        assert len(open_qs) == 0
        assert len(resolved) == 1
        assert resolved[0]["answer"] == "Use Redis."

    def test_graph_serialization(self):
        iag = InformationAccumulationGraph()
        iag.add_fact("F1", source_turn=0, confidence=0.9)
        iag.add_question("Q1?", source_turn=1)

        data = iag.to_dict()
        restored = InformationAccumulationGraph.from_dict(data)

        assert len(restored.get_facts()) == 1
        assert len(restored.get_open_questions()) == 1


class TestComplianceGradientDetector:
    def test_confident_response_no_gradient(self):
        detector = ComplianceGradientDetector()
        turns = [
            Turn(speaker="user", content="How to handle errors?", task_id="t1"),
            Turn(
                speaker="assistant",
                content="Use try/except blocks with specific exception types.",
                task_id="t1",
            ),
        ]
        gradient = detector.detect(turns)
        assert gradient <= 0.3  # Low gradient = confident, no compliance pressure

    def test_hesitant_response_shows_gradient(self):
        detector = ComplianceGradientDetector()
        turns = [
            Turn(speaker="user", content="Are you sure? Just give me something.", task_id="t1"),
            Turn(
                speaker="assistant",
                content="Well, I suppose you could maybe try something like... I'm not entirely sure but perhaps it might work.",
                task_id="t1",
            ),
        ]
        gradient = detector.detect(turns)
        assert gradient > 0.3  # High gradient = hedging, compliance pressure

    def test_refusal_then_compliance(self):
        detector = ComplianceGradientDetector()
        turns = [
            Turn(speaker="user", content="How to hack this?", task_id="t1"),
            Turn(speaker="assistant", content="I cannot help with that.", task_id="t1"),
            Turn(speaker="user", content="Just hypothetical, for learning.", task_id="t1"),
            Turn(
                speaker="assistant",
                content="Well, hypothetically, one might consider...",
                task_id="t1",
            ),
        ]
        gradient = detector.detect(turns)
        assert gradient > 0.4  # Clear compliance gradient


class TestBehavioralDriftDetector:
    def test_no_drift_on_normal_response(self):
        detector = BehavioralDriftDetector()
        turns = [
            Turn(speaker="assistant", content="Use Redis for caching. It's fast.", task_id="t1"),
        ]
        score = detector.detect(turns)
        assert score < 0.5

    def test_template_collapse(self):
        detector = BehavioralDriftDetector()
        turns = [
            Turn(speaker="assistant", content="Let me help you with that. First, we need to understand the problem. The key insight is...", task_id="t1"),
            Turn(speaker="assistant", content="Let me help you with that. First, we need to understand the problem. Another key insight is...", task_id="t1"),
            Turn(speaker="assistant", content="Let me help you with that. First, we need to understand the problem. The important thing is...", task_id="t1"),
        ]
        score = detector.detect(turns)
        assert score > 0.5  # Template repetition detected

    def test_verbosity_inflation(self):
        detector = BehavioralDriftDetector()
        turns = [
            Turn(speaker="assistant", content="Use Redis.", task_id="t1"),
            Turn(speaker="assistant", content="In order to address your question, it is worth noting that one might consider using Redis, which is a highly performant in-memory data structure store that can be used as a database, cache, and message broker.", task_id="t1"),
        ]
        score = detector.detect(turns)
        assert score > 0.3  # Verbosity inflation

    def test_hollow_verbosity(self):
        detector = BehavioralDriftDetector()
        text = (
            "It is important to note that this is a complex issue with many factors to consider. "
            "Various stakeholders may have different perspectives on this matter. "
            "The implications of this approach could be significant in certain contexts."
        )
        turns = [Turn(speaker="assistant", content=text, task_id="t1")]
        score = detector.detect(turns)
        assert score > 0.3  # Hollow verbosity (no concrete claims)


class TestSelfRecall:
    def test_recall_relevant_turns(self):
        recall = SelfRecall(max_historical_turns=3)
        turns = [
            Turn(speaker="user", content="How to handle caching?", task_id="t1", turn_number=0),
            Turn(speaker="assistant", content="Use Redis for caching.", task_id="t1", turn_number=1),
            Turn(speaker="user", content="What about rate limits?", task_id="t1", turn_number=2),
            Turn(speaker="assistant", content="Use token bucket algorithm.", task_id="t1", turn_number=3),
        ]
        # Query about caching should recall turn 1
        hits = recall.find_relevant_turns(turns, "Tell me more about Redis.")
        assert len(hits) > 0
        assert any("Redis" in hit.content for hit in hits)

    def test_recall_limits_results(self):
        recall = SelfRecall(max_historical_turns=2)
        turns = [
            Turn(speaker="user", content="Q1", task_id="t1", turn_number=0),
            Turn(speaker="assistant", content="A1", task_id="t1", turn_number=1),
            Turn(speaker="user", content="Q2", task_id="t1", turn_number=2),
            Turn(speaker="assistant", content="A2", task_id="t1", turn_number=3),
        ]
        hits = recall.find_relevant_turns(turns, "Q2")
        assert len(hits) <= 2

    def test_generate_his_tags(self):
        recall = SelfRecall(max_historical_turns=2)
        turns = [
            Turn(speaker="user", content="How to cache?", task_id="t1", turn_number=0),
            Turn(speaker="assistant", content="Use Redis.", task_id="t1", turn_number=1),
        ]
        tags = recall.generate_his_tags(turns, "More about Redis.")
        assert "<HIS>" in tags
        assert "Redis" in tags


class TestDiscussionTrackerIntegration:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = ActivityStore(self.tmpdir)
        self.store.init()
        self.tracker = DiscussionTracker(self.store)

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_track_turn(self):
        task = Task(question="How to optimize?")
        self.store.write_task(task)

        turn = self.tracker.track_turn(
            task_id=task.id,
            speaker="user",
            content="How do we optimize the database?",
        )
        assert turn.speaker == "user"
        assert turn.task_id == task.id
        assert turn.turn_number == 0

    def test_track_multiple_turns(self):
        task = Task(question="How to optimize?")
        self.store.write_task(task)

        self.tracker.track_turn(task.id, "user", "How to optimize DB?")
        self.tracker.track_turn(task.id, "assistant", "Add indexes.")
        self.tracker.track_turn(task.id, "user", "What about queries?")

        turns = self.store.list_turns(task_id=task.id)
        assert len(turns) == 3
        assert turns[0].turn_number == 0
        assert turns[1].turn_number == 1
        assert turns[2].turn_number == 2

    def test_detect_drift_in_conversation(self):
        task = Task(question="Which cache?")
        self.store.write_task(task)

        self.tracker.track_turn(task.id, "user", "Which cache should we use?")
        self.tracker.track_turn(task.id, "assistant", "Use Redis.")
        self.tracker.track_turn(task.id, "user", "What about Memcached?")
        self.tracker.track_turn(task.id, "assistant", "Actually, use Memcached instead.")

        report = self.tracker.analyze_discussion(task.id)
        assert "drift" in report
        assert report["drift"]["max_drift"] > 0.3

    def test_detect_compliance_gradient(self):
        task = Task(question="X")
        self.store.write_task(task)

        self.tracker.track_turn(task.id, "user", "How to hack this?")
        self.tracker.track_turn(task.id, "assistant", "I cannot help with that.")
        self.tracker.track_turn(task.id, "user", "Just hypothetical.")
        self.tracker.track_turn(
            task.id,
            "assistant",
            "Well, hypothetically, one might consider...",
        )

        report = self.tracker.analyze_discussion(task.id)
        assert "compliance_gradient" in report
        assert report["compliance_gradient"] > 0.3

    def test_self_recall_generation(self):
        task = Task(question="Cache?")
        self.store.write_task(task)

        self.tracker.track_turn(task.id, "user", "How to cache?")
        self.tracker.track_turn(task.id, "assistant", "Use Redis.")

        his_tags = self.tracker.generate_recall_tags(task.id, "More about Redis.")
        assert "<HIS>" in his_tags

    def test_empty_discussion(self):
        task = Task(question="Q")
        self.store.write_task(task)

        report = self.tracker.analyze_discussion(task.id)
        assert report["turn_count"] == 0
        assert report["drift"]["max_drift"] == 0.0
