# activityTree — User Guide

A git-for-decisions system that tracks every branch explored, every dead end hit, and every decision made during AI-assisted development.

## Quick Start

### 1. Initialize

```
atree init
```

Creates `.activitytree/` in the current directory (git-backed store).

### 2. Create a Task

```
atree log task "Can entropy probing accelerate task execution?"
```

Returns `task: <uuid>`. This is now the active HEAD task.

### 3. Explore Branches

```
atree log branch "try small model routing" --reason "entropy might guide model selection" --task <task-id>
```

If `--task` is omitted, uses the current HEAD task.

### 4. Record Decisions

```
atree decide --branch <branch-id> --task <task-id> --reasoning "No speedup found with small models"
```

### 5. Record Outcomes

```
# Dead end — what NOT to try again
atree outcome --decision <decision-id> --result dead_end \
  --evidence "entropy requires model user doesn't want" \
  --learned "entropy probing not viable for small models"

# Successful path
atree outcome --decision <decision-id> --result taken \
  --evidence "15% faster with adaptive sampling" \
  --learned "adaptive sampling is effective"
```

Result types: `taken`, `dead_end`, `blocked`, `partial`

## Visualizing Decision Trees

### Text Node Graph

```
atree graph <task-id> --format text
```

Output:
```
  ┌──────────────────────────────────────────────────┐
  │ TASK                                             │
  │ Question: Can entropy probing accelerate task... │
  │ Status:   open                                   │
  └──────────────────────────────────────────────────┘
     │
     ▼
    ┌──────────────────────────────────────────────────┐
    │ BRANCH [~]                                       │
    │ What: try small model routing                    │
    │ Why:  entropy might guide model selection        │
    └──────────────────────────────────────────────────┘
        │
        ▼
      ┌──────────────────────────────────────────────────┐
      │ DECIDE v1                                        │
      │ No speedup found with small models               │
      └──────────────────────────────────────────────────┘
          │
          ▼
        ┌──────────────────────────────────────────────────┐
        │ [X] DEAD END                                     │
        │ entropy requires model user doesn't want         │
        │ Learned: not viable for small models              │
        └──────────────────────────────────────────────────┘
```

### Mermaid Diagram

```
atree graph <task-id> --format mermaid
```

Produces a Mermaid flowchart that renders in GitHub, VS Code, Obsidian, and any markdown viewer with Mermaid support.

Outcome nodes are color-coded:
- **Green** — `taken` (successful path)
- **Red** — `dead_end` (failed path)
- **Orange** — `blocked` (couldn't proceed)

### Node Icons

| Icon | Meaning |
|------|---------|
| `+` | Branch was taken |
| `x` | Branch hit a dead end |
| `!` | Branch was blocked |
| `~` | Branch still being explored |

## Searching Past Decisions

### Recall (semantic search)

```
atree recall "speed up tasks using entropy"
```

Uses sentence-transformer embeddings to find tasks matching by meaning, not just keywords. Finds paraphrases: "reduce compilation time" matches "optimize build pipeline".

### Check Dead Ends

```
atree check "use entropy for model selection"
```

Before exploring a new approach, check if it matches any known dead end. Returns warnings with evidence and what was learned.

## HEAD Tracking

The system tracks the currently active task via HEAD:

```
atree head                    # Show current active task
atree head --set <task-id>    # Set HEAD manually
atree head --clear            # Clear HEAD
```

HEAD auto-updates when you create a new task or close the current one.

## Confirmation Flow (Hook + MCP)

When Claude Code hooks are active, the flow is:

1. **User sends a message** → `task_stage.py` hook detects a potential task
2. **Hook stages the candidate** → writes to `staged.json` (does NOT create a task)
3. **Claude checks pending** → `atree_pending` shows the staged candidate
4. **Claude asks the user** → "Is this a new task, a continuation, or dismiss?"
5. **User responds** → Claude calls `atree_confirm` or `atree_reject`

This prevents false positives (31% FP rate) from auto-creating tasks.

## MCP Tools (for Claude Code)

All CLI commands are available as MCP tools:

| Tool | Purpose |
|------|---------|
| `atree_init` | Initialize store |
| `atree_log_task` | Create/update a task |
| `atree_log_branch` | Record a branch |
| `atree_decide` | Record a decision |
| `atree_outcome` | Record outcome |
| `atree_show` | Show task details (+ tree) |
| `atree_graph` | Node graph (text or mermaid) |
| `atree_head` | Check active task |
| `atree_stage` | Stage a candidate |
| `atree_pending` | Check staged candidate |
| `atree_confirm` | Confirm staged candidate |
| `atree_reject` | Reject staged candidate |
| `atree_recall` | Semantic search tasks |
| `atree_check` | Check dead ends |
| `atree_diff` | Show task version diff |
| `atree_export` | Export as ADR or PROV-O |

All MCP tools accept a `base` parameter for the project path (default: current directory).

## Export Formats

### ADR (Architecture Decision Record)

```
atree export <task-id> --format adr > decision.md
```

Markdown with full decision tree, evidence, and outcomes.

### PROV-O (W3C Provenance)

```
atree export <task-id> --format prov > provenance.json
```

JSON-LD using W3C PROV ontology: Entity (tasks/branches/outcomes), Activity (decisions).

## Querying

```
# All tasks
atree query

# Only dead-end outcomes
atree query --outcome dead_end

# Tasks since a date
atree query --since 2026-05-01

# Tasks from a specific session
atree query --session abc123
```

## Architecture

```
.activitytree/
├── HEAD                    # Current active task ID
├── staged.json             # Candidate awaiting confirmation
├── README                  # Store marker
├── refs/
│   ├── tasks/<uuid>        # Task refs (commit SHA)
│   ├── branches/<uuid>     # Branch refs
│   ├── decisions/<uuid>    # Decision refs
│   └── outcomes/<uuid>     # Outcome refs
└── objects/                # Git blob store
```

Each entity is a git blob. Refs point to the latest commit. Commits record state transitions. Full git history per entity via `atree diff`.
