"""Core node types: Task, Branch, Decision, Outcome.

Each node serializes to deterministic JSON (sorted keys) so that
identical content always produces the same git blob hash.
"""

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sort_keys_json(obj: dict) -> str:
    """Deterministic JSON with sorted keys for consistent blob hashing."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


@dataclass
class Task:
    question: str
    id: str = field(default_factory=_uuid)
    created_at: str = field(default_factory=_now)
    session_id: str = field(default_factory=_uuid)
    status: str = "open"
    type: str = "task"

    def to_json(self) -> str:
        return _sort_keys_json(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "Task":
        data = json.loads(json_str)
        data.pop("type", None)
        return cls(**data)


@dataclass
class Branch:
    task_id: str
    description: str
    reason: str
    id: str = field(default_factory=_uuid)
    created_at: str = field(default_factory=_now)
    status: str = "explored"
    parent_branch_id: str | None = None
    type: str = "branch"

    def to_json(self) -> str:
        return _sort_keys_json(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "Branch":
        data = json.loads(json_str)
        data.pop("type", None)
        return cls(**data)


@dataclass
class Decision:
    branch_id: str
    task_id: str
    reasoning: str
    id: str = field(default_factory=_uuid)
    created_at: str = field(default_factory=_now)
    version: int = 1
    previous_version_id: str | None = None
    type: str = "decision"

    def to_json(self) -> str:
        return _sort_keys_json(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "Decision":
        data = json.loads(json_str)
        data.pop("type", None)
        return cls(**data)


@dataclass
class Outcome:
    decision_id: str
    result: str
    evidence: str
    learned: str
    id: str = field(default_factory=_uuid)
    created_at: str = field(default_factory=_now)
    type: str = "outcome"

    def to_json(self) -> str:
        return _sort_keys_json(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "Outcome":
        data = json.loads(json_str)
        data.pop("type", None)
        return cls(**data)
