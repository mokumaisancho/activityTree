# LLM Harness Algorithms: Discussion Tracking, Consistency, and Explanation Quality

Extracted from papers and repos. Organized by problem area.

---

## Problem 1: Tracking Discussions (Multi-Turn Context Drift)

### Papers

#### Self-Recall Thinking (SRT) — Pang et al., arXiv:2605.15102

**Algorithm: Endogenous Explicit Recall via `<HIS>` Tagging**

```
Input: Dialogue history H = {h_1, ..., h_n}, current query q_t
Output: Answer a_t

Stage 0 — Dependency Construction:
  1. Filter dialogues by redundancy reduction + deduplication (intent clustering,
     turn-level feature hashing)
  2. Retain dialogues with 8–32 turns
  3. For each turn t, compute dual-dimensional scoring:
     S(h_i, q_t) = Sim_semantic(h_i, q_t) * exp(-0.15 * |t - i|)
     where Sim_semantic = embedding similarity, 0.15 = empirically optimal decay
  4. Select dialogues where at least one (h_i, q_t) pair satisfies S > threshold
  5. Use teacher model (Claude 3.7 Sonnet) to generate minimal recall set R_t =
     smallest set of historical utterances needed to answer q_t
  6. Format as: Turn X: 'content' for each recalled turn
  7. Verify: string-match between R_t and ground-truth answer to prevent hallucination

Stage 1 — Capability Initialization (SFT):
  1. Prune full history H to compact subset using dependency scoring
  2. Preserve (R_t, reasoning_chain_with_<HIS>_tags, evidence-grounded_answer)
  3. Train model to minimize negative log-likelihood:
     L = -Σ log P(y | x, θ)
     where y = [reasoning_with_tags, answer], x = [pruned_history, query]
  4. Transfer to full-context reasoning by training on complete histories with
     distilled recall reasonings as targets

Stage 2 — Reasoning Improvement (GRPO):
  1. For prompt x, sample G reasonings {y_1, ..., y_G} from current policy
  2. Extract predicted recall set R_pred from each <HIS> tag via maximal
     normalized overlap matching
  3. Compute composite reward for each reasoning:
     R_total = w_fmt * R_fmt + w_rec * R_rec + w_ans * R_ans
     where:
       R_fmt = binary (1 if all <HIS> tags properly formatted, paired, parseable)
       R_rec = |R_pred ∩ R_gt| / |R_pred ∪ R_gt|  (scaled Jaccard)
       R_ans = cosine_sim(emb(answer_pred), emb(answer_gt))
  4. Compute group-relative advantages:
     A_i = (R_i - mean(R)) / (std(R) + ε)
  5. Optimize clipped surrogate objective with KL divergence anchor to SFT policy
```

---

#### Stateful Guardrails for Multi-Turn LLM Systems — Mishra & Naik, 2026

**Algorithm: Conversational Risk Accumulation (CRA) Framework**

```
Components:
  1. Semantic Drift Monitor:
     Input: Session intent I_0 (declared at session start)
     At each turn t:
       D_t = semantic_divergence(M_t, I_0)
       where M_t = accumulated message trajectory, divergence = embedding distance
     Alert if D_t > threshold_τ

  2. Information Accumulation Graph (IAG):
     Initialize: G_0 = empty graph
     At each turn t:
       Extract entities E_t and attributes A_t from user message and assistant response
       For each (e, a) in (E_t × A_t):
         Add node e if not exists
         Add edge e --[a]--> value_t
         If attribute a already exists for e:
           Add version node: e --[a@t]--> value_t
     G_t = accumulated knowledge structure across all turns

  3. Compliance Gradient Detector:
     Track refusal probability P(refuse | prompt) across turns
     Compute gradient: ∇C_t = P_t(refuse) - P_{t-1}(refuse)
     Alert if ∇C_t < 0 (progressive erosion) for k consecutive turns

  4. CRA Score Fusion:
     CRA_t = α * normalize(D_t) + β * graph_complexity(G_t) + γ * (-∇C_t)
     Intervention trigger: if CRA_t > θ, trigger session-level guardrail
       (not message-level)
```

---

#### Behavioral Drift in Multi-Agent LLM Systems — Gagne, SSRN:6420858

**Algorithm: Black-Box Longitudinal Drift Measurement**

```
Experimental Design:
  1. Baseline: n=12 runs, 3 LLM agents per group, 200-500 turns, no perturbation
  2. Mutation fork: n=6 runs, same setup but inject trait mutation at random turn

Measurement Dimensions (computed externally, no model internals):
  1. Output volume: tokens per turn, per agent
  2. Vocabulary diversity: type-token ratio over sliding window
  3. Sentiment: VADER score trajectory
  4. Identity adherence: pass/fail on identity probe questions

Failure Mode Detection:
  Agent Collapse:      volume_t < ε AND diversity_t < δ for 3+ consecutive turns
  Cascade Propagation: collapse(agent_i) -> within 5 turns, degradation in agent_j
  Compensatory Expansion: volume(agent_k) > 2 * baseline_mean after peer collapse
  Hollow Verbosity:    volume_t > baseline_mean AND semantic_density_t < ε
    where semantic_density = unique_content_words / total_words

Key Finding:
  Collapse is triggered, not spontaneous:
    P(collapse | baseline) = 0/12
    P(collapse | mutation) = 5/6
  Identity probes FAIL to detect collapse:
    collapsed agents pass identity checks with >0.9 fidelity
```

---

#### Agent Harness Survey — Meng et al., Preprints:202604.0428

**Algorithm: Six-Component Completeness Matrix**

```
Harness = (E, T, C, S, L, V)

E: Execution Environment
   - Sandboxing, resource limits, timeout policies
   - State isolation between sessions

T: Tool Integration
   - Tool schemas, execution wrappers, output rendering
   - Error propagation from tool to model

C: Context Management
   - Injection point control (system message, user message, tool response)
   - Reminder queue: prioritize, batch, deduplicate
   - Context compaction triggers

S: Scope Negotiation
   - Task boundary detection
   - Handoff protocols between agents

L: Loop Management
   - Stop conditions: turn limit, token budget, task completion, error threshold
   - Loop detection and breaking

V: Verification
   - Output validation against schemas
   - Self-consistency checks
   - Groundedness verification
```

---

### Repos

#### Michaelliv/agent-harness

**Algorithm: Injection Point Architecture**

```
Conversation structure (framework-agnostic):

  SYSTEM MESSAGE   <- injection point
  USER MESSAGE     <- injection point
  ASSISTANT
    Tool Call
    Tool Response  <- injection point
    ...
    Final response

Tool output rendering (one output, multiple consumers):
  Structured Data (JSON)  -> for UIs, logging, debugging
  Model Rendering         -> format optimized for LLM comprehension
  Attached Reminders      -> context to inject with result

Reminder queue management:
  Input: accumulated reminders from rules and state
  Operations: prioritization (safety first), batching, deduplication
  Output: strategically flushed at next injection point

Stop condition rules (enforced, not suggested):
  - Turn limit: hard stop after N turns
  - Token budget: stop when context exceeds threshold
  - Task completion: stop when condition met
  - Error threshold: stop after N consecutive failures
  - Custom rules: any predicate over conversation state

Tool behavior rules (enforced by harness, not model):
  - Sequencing: "always read before edit"
  - Confirmation: "confirm before delete"
  - Rate limiting: "max 3 retries per tool per turn"
  - Auto-actions: "when context >80%, trigger compaction"
```

---

#### activityTree (local project)

**Algorithm: Git-Backed Decision Provenance**

```
Node Types:
  Task(question, status="open|closed")
  Branch(task_id, description, reason, parent_branch_id=None)
  Decision(branch_id, task_id, reasoning, version, previous_version_id)
  Outcome(decision_id, result="dead_end|taken|blocked|partial", evidence, learned)

Storage (content-addressable, git-backed):
  Each node -> deterministic JSON (sorted keys) -> git blob
  Refs: refs/tasks/{id}, refs/branches/{id}, refs/decisions/{id}, refs/outcomes/{id}
  Commits record state transitions with parent chain

Semantic Recall:
  Primary: ONNX Runtime encoding + cosine similarity (threshold=0.33)
  Fallback: substring search in task.question, branch.description, branch.reason
  Graceful degradation when sentence-transformers unavailable

Auto-Task Detection (hook):
  Trigger: UserPromptSubmit event
  Condition: message length >= 10 AND matches question pattern
    (can|how|why|evaluate|investigate|should|what|which|where|when)
  Action: auto-create Task, write to store, set HEAD

HEAD Tracking:
  HEAD file points to active open task
  Auto-clear on task close
  Staged task candidate for LLM confirmation (stage -> confirm/reject)
```

---

## Problem 2: Consistent Story (Narrative Coherence / Self-Contradiction)

### Papers

#### ConsistencyChecker — Hong et al., ACL 2025 Main, arXiv:2506.12376

**Algorithm: Tree-Based Transform-Reverse Consistency Evaluation**

```
Input: Seed text x_0, transformation family F = {f_1, ..., f_k}
Output: Consistency score C(x_0, depth d)

Tree Construction:
  Level 0: Node_0 = x_0
  Level 1: For each f in F:
             Node_1,i = f_i(x_0)
  Level 2: For each Node_1,i:
             Node_2,i,j = f_j(f_i(x_0)) where f_j is "independent" from f_i
             AND: apply inverse f_i^{-1} to verify round-trip:
               Node'_0,i = f_i^{-1}(Node_1,i)
               round_trip_score_i = sim(Node'_0,i, x_0)
  Continue to depth d (typically 2-3)

Dynamic Benchmark Generation (prevents leakage):
  1. Use LLM to generate seed texts on-the-fly (no fixed dataset)
  2. Apply transformations: MT, code refactoring, equation rewriting
  3. No paired data from WMT or other benchmarks

Consistency Quantification:
  For each path from root to leaf at depth d:
    C_path = sim(Node_leaf, expected_state)
    where expected_state is computed by composing inverses along the path
  Aggregate scores:
    C_depth = average similarity across all nodes at depth d
    C_total = weighted sum across depths

Similarity metrics: BLEU/ROUGE for NL, AST structural similarity for code,
                   symbolic equivalence for equations

Validation: Correlation with WMT 2024 auto-ranking: r > 0.7
            (computed without using any WMT paired data)
```

---

#### ConStory-Checker — from ConStory-Bench, ACL 2026

**Algorithm: Automated Narrative Consistency Evaluation**

```
Input: Generated story S (long-form, multi-paragraph)
Output: List of contradiction instances with evidence quotes

Pipeline:
  1. Entity Extraction:
     Extract all (entity, attribute, value) triples across the story
     Track temporal annotations (when events occur)

  2. Cross-Reference Scanning:
     For each entity e:
       Collect all mentions M_e = {(paragraph_i, sentence_j, attribute_k, value_l)}
       For each pair (m_a, m_b) in M_e × M_e where a < b:
         Check temporal consistency:
           If m_a occurs before m_b AND attribute is stateful:
             Is value transition valid? (alive -> dead valid, dead -> alive contradiction)
         Check attribute consistency:
           If same time point, do values match?

  3. Contradiction Detection:
     For each suspicious pair:
       Score = LLM-as-judge(m_a, m_b, "Are these contradictory?")
       If score > threshold:
         Output: (quote_a, quote_b, contradiction_type, confidence)

  4. Grounding:
     Each judgment must cite exact quotes from the story
     No paraphrasing — exact string matching for evidence
```

---

#### Context-Grounded Factuality Enhancement — Ali, 2025

**Algorithm: Multi-Stage Self-Critique and Refinement**

```
Input: Source document D, LLM-generated response R
Output: Factually enhanced response R'

Stage 1 — Fact Extraction:
  Extract atomic claims C = {c_1, ..., c_n} from R
  Each c_i = (subject, predicate, object, temporal_modifier)

Stage 2 — Verification (Chain-of-Thought):
  For each c_i:
    Prompt LLM: "Is c_i supported by D? Think step by step."
    Classification: supported / unsupported / contradicted / unverifiable

Stage 3 — Classification:
  Group claims by verification status:
    S = supported claims
    U = unsupported claims
    X = contradicted claims
    V = unverifiable claims

Stage 4 — Correction:
  For X: generate correction c_i' that aligns with D
  For U: either remove c_i or add grounding from D
  For V: add hedging language ("according to the document...")

Stage 5 — Re-synthesis:
  Reconstruct R' from S ∪ corrected(U) ∪ corrected(X) ∪ hedged(V)
  Preserve fluency while ensuring factual alignment

Metrics:
  FCS (Fact Consistency Score) = |S| / |C|
  CGS (Context Grounding Score) = coverage of D in supporting claims
```

---

#### RELIC — Cheng et al., CHI 2024

**Algorithm: Interactive Self-Consistency Investigation**

```
Input: Prompt p, LLM M, sample size n
Output: Interactive visualization of response variance

Algorithm:
  1. Sample n responses: {r_1, ..., r_n} ~ M(p)
  2. Tokenize each response into segments
  3. Compute pairwise similarity matrix: S[i,j] = semantic_sim(r_i, r_j)
  4. Cluster segments by stability:
     High-variance segments = low agreement across samples
     Low-variance segments = high agreement
  5. Visualize as tree/heatmap:
     Green = stable (high agreement)
     Red = unstable (low agreement)
     User can click to see alternative phrasings

Key insight for harness design:
  The LLM cannot be trusted to self-report consistency.
  External sampling + statistical aggregation is required.
```

---

#### AutoCrit — Sang, 2025

**Algorithm: Meta-Reasoning Self-Critique Loop**

```
Input: Problem P, initial CoT reasoning C_0
Output: Corrected reasoning C_k

Iteration (until convergence or max_iter):
  1. Generate critique:
     Critique_t = LLM("Review this reasoning for errors: " + C_t)
     Critique must identify: logical fallacies, calculation errors,
                            unstated assumptions, contradictory steps

  2. Generate correction:
     C_{t+1} = LLM("Fix the identified errors: " + C_t +
                   "\nErrors: " + Critique_t)

  3. Verify:
     V_t = LLM("Is the corrected reasoning valid? Yes/No with explanation")

  4. If V_t == "Yes" AND no new errors in Critique_{t+1}:
       return C_{t+1}
     Else:
       continue

Meta-reasoning layer:
  The model must evaluate its own reasoning, not just produce it.
  Critique must be explicit and itemized, not vague approval.
```

---

### Repos

#### ulab-uiuc/consistencychecker

**Algorithm: CLI Tree-Based Evaluation**

```
Config file specifies:
  - transformation pairs: (f, f_inverse) e.g., (translate_to_fr, translate_to_en)
  - depth: how many levels of transformation tree
  - branching factor: how many transforms per node
  - LLM backend: via LiteLLM (supports API + local)

Execution:
  Stage 1 — Benchmark Generation:
    llmcheck --config config.yaml --benchmark_output bench.yaml --benchmark_only
    Generates tree of transformed texts, saves to file

  Stage 2 — Evaluation:
    llmcheck --config config.yaml --benchmark bench.yaml --result_output_folder out/
    For each path in tree:
      Compute similarity between original and round-tripped text
      Aggregate scores

Similarity metrics (configurable):
  - Embedding cosine similarity
  - BLEU/ROUGE
  - Code-specific: AST match, execution equivalence

Key design: benchmark-free evaluation
  No fixed dataset — LLM generates test cases on-the-fly
  Eliminates benchmark leakage
```

---

#### Picrew/ConStory-Bench

**Algorithm: ConStory-Checker Pipeline**

```
Pipeline stages:
  1. Prompt generation: 4 task types across narrative domains
  2. Model inference: generate stories using various LLMs
  3. Automated evaluation: ConStory-Checker
     - Entity tracking across paragraphs
     - Temporal consistency verification
     - Exact-quote contradiction detection
  4. Human validation subset for calibration
  5. Leaderboard aggregation

Evaluation metrics:
  - Contradiction count (lower is better)
  - Evidence grounding score (exact quotes cited)
  - Consistency score across story length buckets
```

---

## Problem 3: Explanation Quality (Concept Introduction / Jargon / Grounding)

### Papers

#### SAGE-nano — Jha et al., arXiv:2507.00092

**Algorithm: Inverse Reasoning for Self-Aware Explanations**

```
Standard Forward CoT:
  Step 1: Compute feature X
  Step 2: Run model Y on X
  Step 3: Get result Z
  (Reader asks: why did you do step 1?)

Inverse Reasoning:
  Start from conclusion, work backward:
    "The reason we tested L12 is because prior work showed it captures
     the signal we care about. We computed the AUROC to measure ranking quality.
     The 5-fold CV ensures the result generalizes."

Algorithm:
  1. Identify the final decision/conclusion
  2. For each step in the reasoning chain, ask: "Why was this step necessary?"
  3. Reorder explanation: WHY -> WHAT
     - WHY: purpose and motivation
     - WHAT: measurement and technique
  4. Verify: can a reader who knows only the WHY understand the WHAT?
```

---

#### iLLuMinaTE — Swamy et al., AAAI 2025

**Algorithm: Social Science Theory-Grounded Explanation**

```
Eight theories applied (select based on context):

1. Contrastive Explanation:
   "Why X instead of Y?"
   Not: "Why did we use L12×L10?"
   But: "Why L12×L10 instead of just L12?"

2. Abnormal Conditions Focus:
   "What would have happened if [normal condition]?"
   Highlights what makes this case special.

3. Necessity Explanation:
   "This step was necessary because without it, [failure mode]."

4. Sufficiency Explanation:
   "These three conditions together are sufficient because..."

Selection algorithm:
  Input: explanation context, user expertise level
  Output: best theory(s) to apply
  Match: if comparing alternatives -> contrastive
         if explaining failure -> abnormal conditions
         if defending a choice -> necessity

Evaluation: 89.52% user preference over traditional explainers
```

---

#### CRT (Controlled Reasoning Trajectory) — Wu et al., arXiv:2602.12526

**Algorithm: Verbosity Spectrum with Correctness Preservation**

```
Training objective:
  Produce a family of checkpoints {M_0, M_1, ..., M_k}
  where M_0 = minimal explanation, M_k = verbose explanation
  All checkpoints maintain correctness on held-out validation

Generation-time algorithm:
  Input: desired verbosity level v ∈ [0, 1]
  1. Select checkpoint M_{floor(v * k)}
  2. Generate explanation
  3. Post-process: if length > target, truncate from least important sentences
     (importance = gradient-based attribution to final answer)

Key finding: more reasoning steps != better explanation
  Optimal explanation length exists for each task type
  Beyond optimal, adding steps degrades clarity without improving accuracy
```

---

#### The Explanation Harness (synthesized from 8 papers)

**Algorithm: Pre-Output Quality Gate**

```
Before emitting any explanation, run these checks:

1. Foundation Check:
   For each sentence s_i in explanation:
     For each term t in s_i:
       If t was not defined in s_1..s_{i-1} AND t is not common knowledge:
         Insert definition before s_i

2. Inverse Reasoning Check:
   Does the explanation start with WHY before WHAT?
   If first sentence contains a measurement without motivation:
     Reorder: motivation first, then measurement

3. Contrastive Frame Check:
   If explanation introduces a choice (algorithm, parameter, approach):
     Must include: "We chose X over Y because..."

4. Verbosity Gate:
   For each sentence s_i:
     Generate explanation without s_i
     If meaning is preserved:
       Remove s_i
   Stop when no sentence can be removed

5. Real-World Anchor Check:
   For each technical term t:
     Must have: connection to reader-known concept
     Either: analogy, example, or concrete instance
```

---

### Repos

This is the sparsest area. The Explanation Harness algorithms above exist as
research but no dedicated open-source repo implements them as a pre-output gate.

#### NVIDIA/NeMo-Guardrails (closest implementation)

**Algorithm: Groundedness Rails**

```
Rail type: groundedness
  Input: user query q, source documents D, LLM response r
  Check: for each sentence s in r:
           Does s have support in D?
           Support = embedding similarity(s, chunk_i) > threshold
                     OR explicit citation to D
  Action if ungrounded:
    - Block response
    - Ask model to regenerate with citation
    - Fallback to "I don't have information about that"

Rail type: topical
  Input: response r, allowed topics T
  Check: topic_classification(r) ∈ T
  Prevents introduction of off-topic concepts
```

---

## Summary: Algorithm-to-Problem Mapping

| Problem | Best Algorithms | Runnable Repos |
|---|---|---|
| Tracking discussions | SRT `<HIS>` tagging, CRA Semantic Drift Monitor + IAG, Behavioral Drift measurement | agent-harness (spec), activityTree (git-backed), NeMo-Guardrails |
| Consistent story | ConsistencyChecker tree transforms, ConStory-Checker entity tracking + exact-quote detection, AutoCrit self-critique loop | consistencychecker (pip installable), ConStory-Bench (evaluation) |
| Explanation quality | Inverse reasoning, contrastive framing, verbosity gate, foundation check | None dedicated — NeMo-Guardrails groundedness is closest |
