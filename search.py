"""Semantic search using ONNX Runtime (no PyTorch).

On-the-fly encoding — no pre-computed embeddings, no cache.
Encode query + each stored entity at search time.
Gracefully degrades to substring search when model is unavailable.
"""

import logging
import os
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from store import ActivityStore

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.33
ONNX_MODEL_PATH = os.path.expanduser("~/.cache/activitytree/onnx/optimum-minilm")

_session = None
_tokenizer = None


def _get_encoder():
    """Lazy-init ONNX session + tokenizer. Returns (session, tokenizer) or (None, None)."""
    global _session, _tokenizer
    if _session is not None:
        return _session, _tokenizer
    try:
        import onnxruntime as ort
        from transformers import AutoTokenizer

        model_file = os.path.join(ONNX_MODEL_PATH, "model.onnx")
        if not os.path.exists(model_file):
            logger.warning("ONNX model not found at %s", model_file)
            return None, None

        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        _session = ort.InferenceSession(model_file, sess_opts=sess_opts, providers=["CPUExecutionProvider"])
        _tokenizer = AutoTokenizer.from_pretrained(ONNX_MODEL_PATH)
        logger.info("ONNX encoder loaded from %s", ONNX_MODEL_PATH)
    except Exception as e:
        logger.warning("ONNX encoder unavailable: %s", e)
        _session = None
        _tokenizer = None
    return _session, _tokenizer


def _encode_batch(texts: list[str]) -> np.ndarray | None:
    """Encode texts to normalized embeddings via ONNX Runtime. Returns (N, 384) array."""
    session, tokenizer = _get_encoder()
    if session is None:
        return None

    encoded = tokenizer(texts, padding=True, truncation=True, max_length=128, return_tensors="np")
    feed = {
        "input_ids": encoded["input_ids"].astype(np.int64),
        "attention_mask": encoded["attention_mask"].astype(np.int64),
    }
    if "token_type_ids" in {inp.name for inp in session.get_inputs()}:
        feed["token_type_ids"] = encoded.get(
            "token_type_ids", np.zeros_like(encoded["input_ids"])
        ).astype(np.int64)

    outputs = session.run(["last_hidden_state"], feed)
    token_embs = outputs[0]
    mask = encoded["attention_mask"][:, :, np.newaxis].astype(np.float32)
    pooled = np.sum(token_embs * mask, axis=1) / np.clip(np.sum(mask, axis=1), 1e-9, None)
    norms = np.linalg.norm(pooled, axis=1, keepdims=True)
    return pooled / np.where(norms == 0, 1, norms)


def _encode(text: str) -> list[float] | None:
    vecs = _encode_batch([text])
    if vecs is None:
        return None
    return vecs[0].tolist()


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _cosine_similarity_batch(query_vec: np.ndarray, corpus_vecs: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between one query and N corpus vectors."""
    dots = corpus_vecs @ query_vec
    norms_q = np.linalg.norm(query_vec)
    norms_c = np.linalg.norm(corpus_vecs, axis=1)
    denom = norms_q * norms_c
    denom = np.where(denom == 0, 1, denom)
    return dots / denom


def semantic_recall(store: "ActivityStore", query: str) -> list:
    """Search tasks by semantic similarity. Falls back to substring."""
    from model import Task

    query_vecs = _encode_batch([query])
    if query_vecs is None:
        return store._substring_recall(query)

    query_vec = query_vecs[0]
    tasks = store.list_tasks()
    if not tasks:
        return []

    # Batch-encode all task texts
    texts = []
    for task in tasks:
        text = f"{task.question}"
        for b in store.list_branches(task_id=task.id):
            text += f" {b.description} {b.reason}"
        texts.append(text)

    corpus_vecs = _encode_batch(texts)
    if corpus_vecs is None:
        return store._substring_recall(query)

    sims = _cosine_similarity_batch(query_vec, corpus_vecs)
    results: list[tuple[float, Task]] = []
    for i, task in enumerate(tasks):
        if sims[i] >= SIMILARITY_THRESHOLD:
            results.append((float(sims[i]), task))

    # Include substring matches at sim=1.0
    substring_matches = store._substring_recall(query)
    seen_ids = {r[1].id for r in results}
    for t in substring_matches:
        if t.id not in seen_ids:
            results.append((1.0, t))

    results.sort(key=lambda x: x[0], reverse=True)
    return [t for _, t in results]


def semantic_check_dead_ends(store: "ActivityStore", query: str) -> list:
    """Check dead ends by semantic similarity. Falls back to substring."""
    from model import Outcome

    query_vecs = _encode_batch([query])
    if query_vecs is None:
        return store._substring_check_dead_ends(query)

    query_vec = query_vecs[0]
    outcomes = [o for o in store.list_outcomes() if o.result == "dead_end"]
    if not outcomes:
        return []

    texts = []
    for outcome in outcomes:
        parts = [outcome.evidence]
        if len(outcome.learned) > 3:
            parts.append(outcome.learned)
        decision = store.read_decision(outcome.decision_id)
        if decision:
            if len(decision.reasoning) > 3:
                parts.append(decision.reasoning)
            branch = store.read_branch(decision.branch_id)
            if branch:
                parts.append(branch.description)
                if len(branch.reason) > 3:
                    parts.append(branch.reason)
        texts.append(" ".join(parts))

    corpus_vecs = _encode_batch(texts)
    if corpus_vecs is None:
        return store._substring_check_dead_ends(query)

    sims = _cosine_similarity_batch(query_vec, corpus_vecs)
    results: list[tuple[float, Outcome]] = []
    for i, outcome in enumerate(outcomes):
        if sims[i] >= SIMILARITY_THRESHOLD:
            results.append((float(sims[i]), outcome))

    substring_matches = store._substring_check_dead_ends(query)
    seen_ids = {r[1].id for r in results}
    for o in substring_matches:
        if o.id not in seen_ids:
            results.append((1.0, o))

    results.sort(key=lambda x: x[0], reverse=True)
    return [o for _, o in results]
