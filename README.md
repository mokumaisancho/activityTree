# activityTree — Git for Decisions

Track every branch explored, every dead end hit, and every decision made during AI-assisted development. Stop re-exploring known failures. Recall why decisions were made.

```
Task: Can entropy probing accelerate task execution?
  [~] Branch: try small model routing
      Decision: No speedup found with small models
      Outcome: dead_end — entropy requires model user doesn't want
        Learned: entropy probing not viable for small models
```

## What This Solves

Code has git. Decisions have nothing. When exploring a complex problem:

- Multiple hypotheses are tried
- Dead ends are hit and forgotten
- Future sessions re-explore the same failures
- There is no way to recall why a path was abandoned

activityTree brings the same versioning, branching, and history that git gives to code — to decisions.

## Quick Start

### Install

```bash
pip install click gitpython
python cli.py init
```

### Log a Task

```bash
python cli.py log task "Can entropy probing accelerate task execution?"
# task: <uuid>
```

### Explore a Branch

```bash
python cli.py log branch "try small model routing" \
  --reason "entropy might guide model selection" \
  --task <task-id>
# branch: <uuid>
```

### Record a Decision

```bash
python cli.py decide --branch <branch-id> --task <task-id> \
  --reasoning "No speedup found with small models"
# decision: <uuid>
```

### Record an Outcome

```bash
python cli.py outcome --decision <decision-id> --result dead_end \
  --evidence "entropy requires model user doesn't want" \
  --learned "entropy probing not viable for small models"
```

Result types: `taken`, `dead_end`, `blocked`, `partial`

### Visualize

```bash
# ASCII tree
python cli.py graph <task-id> --format text

# Mermaid diagram (GitHub, VS Code, Obsidian)
python cli.py graph <task-id> --format mermaid
```

### Search History

```bash
# Semantic search across all tasks
python cli.py recall "speed up tasks using entropy"

# Check if an approach is a known dead end
python cli.py check "use entropy for model selection"
```

## Core Model

| Entity | Purpose |
|--------|---------|
| **Task** | The question being explored |
| **Branch** | An approach or hypothesis tried |
| **Decision** | Why a path was chosen or abandoned |
| **Outcome** | Result + what was learned |

Each entity is versioned with timestamps and stored as a git blob. Full history per entity via `diff`.

## Architecture

```
.activitytree/
├── HEAD                    # Current active task ID
├── staged.json             # Candidate awaiting confirmation
├── refs/
│   ├── tasks/<uuid>        # Task refs (commit SHA)
│   ├── branches/<uuid>     # Branch refs
│   ├── decisions/<uuid>    # Decision refs
│   └── outcomes/<uuid>     # Outcome refs
└── objects/                # Git blob store
```

## MCP Server

activityTree exposes all CLI commands as MCP tools for Claude Code integration:

| Tool | Purpose |
|------|---------|
| `atree_init` | Initialize store |
| `atree_log_task` | Create/update a task |
| `atree_log_branch` | Record a branch |
| `atree_decide` | Record a decision |
| `atree_outcome` | Record outcome |
| `atree_show` | Show task details |
| `atree_graph` | Node graph (text/mermaid) |
| `atree_recall` | Semantic search |
| `atree_check` | Check dead ends |
| `atree_export` | Export ADR or PROV-O |

See [INTEGRATION.md](INTEGRATION.md) for hook setup and [USERGUIDE.md](USERGUIDE.md) for full usage.

## Export Formats

- **ADR** — Architecture Decision Record markdown with full decision tree
- **PROV-O** — W3C PROV-O JSON-LD provenance graph

## Docs

- [USERGUIDE.md](USERGUIDE.md) — Full CLI and MCP reference
- [INTEGRATION.md](INTEGRATION.md) — Hook and MCP setup
- [PLAN.md](PLAN.md) — Design rationale and architecture
- [LLM_HARNESS_ALGORITHMS.md](LLM_HARNESS_ALGORITHMS.md) — Research on discussion tracking, consistency, and explanation quality

## License

MIT
