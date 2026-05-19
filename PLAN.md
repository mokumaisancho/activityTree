# activityTree — Git for Decisions

## Problem Statement

In AI-assisted development, code has git for version control, but decisions have
nothing. When exploring a research question or debugging a complex issue, multiple
branches are tried (hypotheses, approaches, dead ends) but none of this is tracked.
Result: conversations spiral through half-answered questions, dead-end branches get
re-explored in future sessions, and there is no way to recall why a decision was made.

**Proof:** The conversation that spawned this project had 9 tasks emerge, zero tracked,
5 dead-end branches explored, zero documented. Total wasted turns: ~30.

**Existing tools don't solve this:**
- Git tracks file diffs, not reasoning
- Claude Code TaskCreate/TaskUpdate tracks "do X, mark done" — not branches, reasons, or outcomes
- ADRs record final decisions, not the exploration tree
- PROV-AGENT tracks agent interactions, not WHY decisions were made

## Expected Resolution

activityTree: a version-controlled decision provenance system that captures the full
decision lifecycle — task emergence, branch exploration, path selection, reasoning,
and outcomes — as a first-class versioned artifact, recallable across sessions.

## Existing Repos (Do Not Reinvent)

| Repo | What it does | What we reuse |
|------|-------------|---------------|
| [PyGit](https://github.com/JafarShamzsi/pygit) | Git implementation in Python from scratch | **Core storage engine.** Content-addressable objects, hash-chain versioning, zlib compression — all implemented. Adapt blob/tree/commit to our Task/Branch/Decision model instead of building custom JSONL. |
| [agent-prov](https://github.com/phoenix-assistant/agent-prov) | Git-native provenance for AI code | Hook pattern for git integration. How they intercept git operations and attach provenance metadata. |
| [Provenance CLI](https://github.com/nndn/Provenance) | Requirements in markdown, CLI queryable | CLI structure (init/log/query). How they teach AI agents to read requirements. Markdown-as-storage pattern. |
| [ADR archive](https://github.com/joelparkerhenderson/architecture-decision-record) | Decision record templates | ADR template structure (context/decision/consequences). We extend this: ADR = final decision only. activityTree = full exploration tree including abandoned branches. |
| W3C PROV-O ontology | Entity/Activity/Agent provenance model | Vocabulary for export: wasDerivedFrom, wasGeneratedBy, wasAttributedTo. We use internally for PROV-O export only — not as our primary model. |
| [PROV-AGENT paper](https://arxiv.org/abs/2508.02866) | Provenance for agentic workflows | MCP integration pattern, how they capture agent-to-agent interactions. Our hook integration follows their event capture model. |
| [GitPython](https://github.com/gitpython-developers/GitPython) | Python git library | Used by PyGit and agent-prov. We use directly for git object operations instead of reimplementing. |

## Architecture Optimization

**Key insight:** Don't build custom JSONL storage with content hashing. Git already IS a
content-addressable filesystem. Reuse git's object model directly.

### Why not JSONL (as originally planned)

| Custom JSONL | Git objects |
|-------------|-------------|
| Build SHA-256 hashing from scratch | Git does it for free |
| Build append-only log from scratch | Git reflog does it for free |
| Build content deduplication from scratch | Git blobs deduplicate by content hash automatically |
| Build version diff from scratch | `git diff` does it for free |
| Build branch semantics from scratch | Git branches do it for free |
| Build compression from scratch | Git zlib-compresses objects automatically |
| No ecosystem tooling | All git tools work (log, show, blame, grep) |

### Git object mapping

```
Git Blob    → Decision content (reasoning text, outcome, evidence)
Git Tree    → Task structure (branches, decisions, outcomes as entries)
Git Commit  → Snapshot of task state (author = session, message = summary)
Git Branch  → Exploration branch (abandoned = unmerged, taken = merged to main)
Git Tag     → Milestone (task closed, decision finalized)
```

### Storage layout

```
.activitytree/              # Initialized by `atree init`
  objects/                  # Git-style content-addressable objects
    ab/
      cd1234...             # zlib-compressed decision content
  refs/
    tasks/                  # One ref per task
      <task-id>             # Points to latest commit for this task
    branches/               # One ref per exploration branch
      <branch-id>           # Points to latest commit for this branch
  HEAD                      # Current active task
  sessions/                 # Session metadata
    <session-id>.json       # Session start/end, tasks worked on
```

### Revised module structure

```
activityTree/
  model/           # Task, Branch, Decision, Outcome dataclasses
  store/           # Git object store wrapper (using GitPython or direct)
  cli/             # CLI: init, log, branch, decide, show, query, diff, recall
  hooks/           # Claude Code hook integration
  recall/          # Cross-session search (wraps git log --grep)
  export/          # W3C PROV-O, ADR format exporters
  tests/           # pytest suite
```

### Core Data Model

```python
@dataclass
class Task:
    id: str              # UUID
    question: str        # What was asked
    created_at: str      # ISO timestamp
    session_id: str      # Which conversation spawned it
    status: str          # open | closed | abandoned

@dataclass
class Branch:
    id: str
    task_id: str         # Parent task
    description: str     # What approach was considered
    reason: str          # Why this branch was explored
    created_at: str
    status: str          # explored | taken | abandoned | blocked
    parent_branch_id: str | None  # For sub-branches

@dataclass
class Decision:
    id: str
    branch_id: str       # Which branch was chosen
    task_id: str
    reasoning: str       # Why this path was taken
    chosen_at: str
    version: int         # Incremented on updates
    previous_version_id: str | None  # Hash chain

@dataclass
class Outcome:
    id: str
    decision_id: str
    result: str          # success | dead_end | blocked | partial
    evidence: str        # What supported this conclusion
    learned: str         # What was learned (even from failures)
    recorded_at: str
```

### Versioning Model

Decisions ARE git objects. No custom implementation:
- Each decision version is a git blob (zlib-compressed, content-addressed by SHA-1)
- Task structure is a git tree (maps branch names to decision blobs)
- Each state change is a git commit (author = session_id, timestamp, summary message)
- Branch exploration = git branch (unmerged = abandoned, merged = taken)
- `atree diff` = `git diff` between commits on the same ref
- `atree log` = `git log` on a task ref with custom format

This eliminates T6 (custom version diff) and T2 (custom storage) entirely — git does both.

## Development Plan (Optimized)

### Phase 1: Foundation (MVP-0) — 5h

Data model + git-backed store + CLI. Reuse GitPython, don't build storage from scratch.

| Task | Agent | Hours | Depends on | Acceptance Criteria |
|------|-------|-------|-----------|-------------------|
| T1: Data model + serialization — Task/Branch/Decision/Outcome as dataclasses with `to_blob()`/`from_blob()` for git object storage | architect | 2h | — | `from model import Task, Branch, Decision, Outcome` works. Each has `to_json()` and `from_json()`. Blob content is deterministic JSON (sorted keys). |
| T2: Git-backed store — init repo, write/read objects, create refs per task, commit on state changes | storage | 1.5h | T1 | `atree init` creates bare git repo at `.activitytree/`. `store.write(task)` creates blob + commit + updates ref. `store.read(task_id)` reads from ref. Uses GitPython, no custom hashing. |
| T3: CLI framework — `init`, `log`, `show` with Click subcommands | cli | 1.5h | T1, T2 | `atree init` in project dir. `atree log task "Can X do Y?"` creates task ref + initial commit. `atree log branch --task T1 --reason "hypothesized small model routing" "try small model"`. `atree show T1` prints tree. |

### Phase 2: Decision Lifecycle (MVP-1) — 5h

Decision recording, outcomes, visualization. Diff is free (git diff).

| Task | Agent | Hours | Depends on | Acceptance Criteria |
|------|-------|-------|-----------|-------------------|
| T4: Decision + outcome recording — `atree decide` and `atree outcome` commands | cli | 2h | T3 | `atree decide --branch B1 --reasoning "shadow data shows 60% routine"` creates Decision blob + commit. `atree outcome --decision D1 --result dead_end --evidence "98% needs API" --learned "entropy requires model"` creates Outcome + marks branch. |
| T5: Tree visualization — `atree show TASK_ID --tree` with ASCII rendering | cli | 1.5h | T4 | Renders decision tree: root=Task, branches with status indicators (TAKEN/DEAD_END/BLOCKED), outcome labels on leaves. Color-coded. |
| T6: Diff (free with git) — `atree diff TASK_ID` wraps `git diff` on task ref | cli | 0.5h | T2 | `atree diff T1` shows `git log` style history of all state changes for task. Decision reasoning changes highlighted. |
| T7: Export — `atree export --format prov TASK_ID` and `--format adr` | architect | 1h | T4 | W3C PROV-O JSON-LD export. ADR markdown export. Both capture the full tree, not just final decision. |

### Phase 3: Automatic Capture (MVP-2) — 6h

Hook integration. Reuse agent-prov's hook patterns.

| Task | Agent | Hours | Depends on | Acceptance Criteria |
|------|-------|-------|-----------|-------------------|
| T8: Hook: task detection from UserPromptSubmit | hooks | 2h | T3 | Installed in `.claude/settings.json`. User messages containing questions (regex: "can|how|why|evaluate|investigate|is X") → auto-creates Task + initial commit. No false positives on short messages (<10 chars). |
| T9: Hook: branch detection from Agent spawns | hooks | 1.5h | T8 | When Agent tool is called, creates Branch linked to current Task. Subagent's task description stored as branch reason. Current task tracked via HEAD ref. |
| T10: Hook: closure detection from conversation patterns | hooks | 1.5h | T8, T9 | Detects task closure: user changes topic, explicit "done/no/next", or new task created while previous is open. Marks previous task closed with outcome summary. |
| T11: Hook: verification capture (shadow data 27KB proposal) | hooks | 1h | T8 | Bash results matching `ruff|pytest|mypy|black` → extract summary (pass/fail counts, failure names). Stored as Outcome evidence. No full output stored — summary only. |

### Phase 4: Cross-Session Intelligence (MVP-3) — 4h

Recall and dead-end detection. Reuse `git log --grep` instead of custom indexing.

| Task | Agent | Hours | Depends on | Acceptance Criteria |
|------|-------|-------|-----------|-------------------|
| T12: Recall engine — `atree recall "topic"` wraps `git log --all --grep` | recall | 1.5h | T2 | `atree recall "entropy probing"` searches all commit messages and blob contents across all task refs. Returns matching tasks with summaries. Uses git grep under the hood — no custom index needed. |
| T13: Dead-end detection — `atree check "approach"` before exploration | recall | 1.5h | T12 | `atree check "use small model for routing"` searches past outcomes with result=dead_end. Returns warning with original date, reason, and evidence. Hook integration: auto-check before Agent spawn. |
| T14: Query engine — `atree query --outcome dead_end --since 2026-05-01` | cli | 1h | T5, T12 | Structured query across all tasks. Filters by outcome, date range, session. Returns JSON or table format. |

### Phase 5: Testing & Validation — 3h

| Task | Agent | Hours | Depends on | Acceptance Criteria |
|------|-------|-------|-----------|-------------------|
| T15: pytest suite | tester | 2h | All above | >80% coverage. Tests: git store integrity (blob hash round-trip), ref updates, CLI commands, hook event parsing, recall accuracy, dead-end detection on known dead branches. |
| T16: Integration test — replay entropy conversation | tester | 1h | T15 | Manually replay the 9 tasks / 5 dead-end branches from the conversation that spawned this project. Verify: all 9 tasks captured, 5 dead ends flagged, `atree check "small model routing"` fires warning. |

## Dependency Graph (No Contradictions)

```
T1 (data model)
└── T2 (git store) → T3 (CLI framework)
    ├── T4 (decide + outcome) → T5 (tree viz) → T14 (query)
    │   └── T7 (export)
    ├── T6 (diff — free with git)
    ├── T8 (hook: task detect) → T9 (hook: branch detect)
    │   └── T10 (hook: closure)
    │       └── T11 (hook: verification)
    └── T12 (recall) → T13 (dead-end detect)
                         └── T14 (query)

T15 (tests) → T16 (integration)
```

Strict order: T1→T2→T3 before all else. T4+T6+T8+T12 parallel after T3.
T5+T7 after T4. T9→T10→T11 sequential. T12→T13→T14 sequential.
T15 after all implementation. T16 after T15.

## Agent Assignments

| Agent | Role | Tasks | Rationale |
|-------|------|-------|-----------|
| **architect** | Data model, serialization, exports | T1, T7 | Needs to understand git blob mapping + PROV-O vocabulary |
| **storage** | Git-backed store via GitPython | T2 | Needs git internals knowledge. Reuses PyGit patterns. |
| **cli** | CLI framework, commands, visualization, query | T3, T4, T5, T6, T14 | Click framework is consistent across all commands |
| **hooks** | Claude Code hooks, event parsing | T8, T9, T10, T11 | Hook scripts are a distinct subsystem. Sequential: each builds on previous. |
| **recall** | Cross-session search, dead-end detection | T12, T13 | `git log --grep` wrapper + similarity matching |
| **tester** | Test suite, integration test | T15, T16 | Tests depend on all implementation being complete |

## ETA Summary

| Phase | Tasks | Hours | Parallelizable | Calendar (2 agents) |
|-------|-------|-------|---------------|-------------------|
| Phase 1: Foundation | T1-T3 | 5h | T1+T2 sequential, T3 after | ~3h |
| Phase 2: Lifecycle | T4-T7 | 5h | T4→T5+T6+T7 parallel | ~3h |
| Phase 3: Hooks | T8-T11 | 6h | T11 parallel with T10 | ~4h |
| Phase 4: Recall | T12-T14 | 4h | T14 after T12+T13 | ~3h |
| Phase 5: Testing | T15-T16 | 3h | Sequential | ~3h |
| **Total** | **16 tasks** | **23h** | | **~16h (2 sessions)** |

**Savings vs original plan: 9h (32h → 23h)** by eliminating custom JSONL storage,
custom hashing, custom diff engine, and custom session indexing. Git provides all of these.

## MVP Scope

**MVP-0 (must ship first):** T1-T3. Manual decision logging with git-backed CLI. 5h.
**MVP-1 (first usable):** T4-T7. Full lifecycle + tree viz + diff + export. +5h.
**MVP-2 (automatic):** T8-T11. Hook-based auto-capture. +6h.
**MVP-3 (intelligent):** T12-T14. Cross-session recall + dead-end prevention. +4h.

## Estimated Outcome

After completion:
- Every research task explored in conversation is automatically captured
- Full decision tree is queryable: `atree show TASK_ID --tree`
- Dead-end branches trigger warnings when re-approached: `atree check "approach description"`
- Decisions are versioned: updates preserve history, `atree diff` shows reasoning evolution
- Cross-session: new conversations recall all past decisions on a topic via `atree recall`
- Storage is git-native: zlib-compressed, content-addressed, deduplicated automatically
- All git tooling works: `git log`, `git grep`, `git diff` on `.activitytree/`
- ~27KB per session of additional storage (from shadow data analysis)
- Zero API overhead: all capture is local via hooks
- 6 agents reduced to 5 (no separate versioning agent — git handles it)
