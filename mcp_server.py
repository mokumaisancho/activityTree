"""activityTree MCP Server — git for decisions, as Claude Code tools.

This server exposes activityTree commands as MCP tools so Claude can
call them naturally during conversation without CLAUDE.md instructions.

Tool trigger conditions are embedded in descriptions so Claude knows
WHEN to call each tool.
"""


from mcp.server.fastmcp import FastMCP

from store import resolve_base


class _ToolState:
    """Holds store reference for tool functions."""

    def __init__(self, base_path: str):
        self.base_path = resolve_base(base_path)
        self._store = None

    def _get_store(self):
        from store import ActivityStore

        if self._store is None:
            self._store = ActivityStore(self.base_path)
        return self._store

    def init(self) -> str:
        store = self._get_store()
        store.init()
        return f"Initialized activityTree in {store.repo_path}"

    def log_task(self, question: str, session_id: str = "", task_id: str = "", status: str = "open") -> str:
        from model import Task

        store = self._get_store()
        if task_id:
            t = store.read_task(task_id)
            if t is None:
                return f"Error: Task {task_id} not found"
            t.question = question
            t.status = status
        else:
            t = Task(question=question, session_id=session_id)
        store.write_task(t)
        return f"task: {t.id}"

    def log_branch(self, description: str, reason: str, task_id: str = "") -> str:
        from model import Branch

        store = self._get_store()
        if not task_id:
            head = store.get_head()
            if not head:
                return "Error: No active task (HEAD is empty). Create a task first."
            task_id = head.id
        t = store.read_task(task_id)
        if t is None:
            return f"Error: Task {task_id} not found"
        b = Branch(task_id=task_id, description=description, reason=reason)
        store.write_branch(b)
        return f"branch: {b.id}"

    def decide(self, branch_id: str, task_id: str, reasoning: str) -> str:
        from model import Decision

        store = self._get_store()
        b = store.read_branch(branch_id)
        if b is None:
            return f"Error: Branch {branch_id} not found"
        d = Decision(branch_id=branch_id, task_id=task_id, reasoning=reasoning)
        store.write_decision(d)
        return f"decision: {d.id}"

    def outcome(self, decision_id: str, result: str, evidence: str, learned: str) -> str:
        from model import Outcome

        store = self._get_store()
        d = store.read_decision(decision_id)
        if d is None:
            return f"Error: Decision {decision_id} not found"
        o = Outcome(decision_id=decision_id, result=result, evidence=evidence, learned=learned)
        store.write_outcome(o)
        return f"outcome: {o.id}"

    def show(self, task_id: str, tree: bool = False) -> str:
        store = self._get_store()
        t = store.read_task(task_id)
        if t is None:
            return f"Error: Task {task_id} not found"
        lines = [
            f"Task: {t.id}",
            f"Question: {t.question}",
            f"Status: {t.status}",
            f"Created: {t.created_at}",
        ]
        if tree:
            branches = store.list_branches(task_id)
            if not branches:
                lines.append("\n  (no branches)")
            else:
                lines.append("")
                for b in branches:
                    icon = {"explored": "~", "taken": "+", "dead_end": "x", "blocked": "!"}.get(b.status, "?")
                    lines.append(f"  [{icon}] Branch: {b.description}")
                    lines.append(f"      Reason: {b.reason}")
                    for d in store.list_decisions(branch_id=b.id):
                        lines.append(f"      Decision: {d.reasoning[:80]}")
                        for o in store.list_outcomes(decision_id=d.id):
                            lines.append(f"      Outcome: {o.result} — {o.evidence[:60]}")
                            lines.append(f"        Learned: {o.learned[:60]}")
        return "\n".join(lines)

    def graph(self, task_id: str, fmt: str = "text") -> str:
        store = self._get_store()
        t = store.read_task(task_id)
        if t is None:
            return f"Error: Task {task_id} not found"
        if fmt == "mermaid":
            return self._graph_mermaid(store, t)
        return self._graph_text(store, t)

    def _graph_text(self, store, task) -> str:
        """ASCII node-graph with decision flow, timestamps, and outcomes."""
        W = 52
        branches = store.list_branches(task.id)

        def _box(prefix: str, label: str, lines_data: list[str]) -> list[str]:
            """Render a box node: prefix is left margin, label is node type, lines_data are content rows."""
            result = []
            result.append(f"{prefix}┌{'─' * (W + 2)}┐")
            result.append(f"{prefix}│ {label:<{W}} │")
            for row in lines_data:
                result.append(f"{prefix}│ {row[:W]:<{W}} │")
            result.append(f"{prefix}└{'─' * (W + 2)}┘")
            return result

        lines = []
        lines += _box("  ", "TASK", [
            f"Question: {task.question}",
            f"ID:       {task.id[:36]}",
            f"Created:  {task.created_at[:19]}",
            f"Status:   {task.status}",
        ])

        for i, b in enumerate(branches):
            is_last = i == len(branches) - 1
            p = "  │" if not is_last else "   "

            b_icon = {"explored": "~", "taken": "+", "dead_end": "x", "blocked": "!"}.get(b.status, "?")
            lines.append(f"{p}   │")
            lines.append(f"{p}   ▼")
            lines += _box(f"{p} ", f"BRANCH [{b_icon}]", [
                f"What: {b.description}",
                f"Why:  {b.reason}",
                f"When: {b.created_at[:19]}",
            ])

            decisions = store.list_decisions(branch_id=b.id)
            for j, d in enumerate(decisions):
                dp = "  │" if not is_last else "   "
                lines.append(f"{dp}       │")
                lines.append(f"{dp}       ▼")
                lines += _box(f"{dp}   ", f"DECIDE v{d.version}", [
                    f"{d.reasoning}",
                    f"When: {d.created_at[:19]}",
                ])

                for o in store.list_outcomes(decision_id=d.id):
                    o_icon = {"dead_end": "X", "taken": ">>", "blocked": "!!", "partial": "~"}.get(o.result, "?")
                    o_label = {"dead_end": "DEAD END", "taken": "TAKEN", "blocked": "BLOCKED", "partial": "PARTIAL"}.get(o.result, o.result)
                    lines.append(f"{dp}          │")
                    lines.append(f"{dp}          ▼")
                    lines += _box(f"{dp}      ", f"[{o_icon}] {o_label}", [
                        f"{o.evidence}",
                        f"Learned: {o.learned}",
                        f"When: {o.created_at[:19]}",
                    ])

            if not decisions:
                lines.append(f"{p}          (no decisions yet)")

        if not branches:
            lines.append(f"       (no branches yet)")

        lines.append("")
        return "\n".join(lines)

    def _graph_mermaid(self, store, task) -> str:
        """Mermaid flowchart — renderable in GitHub, VS Code, markdown viewers."""
        branches = store.list_branches(task.id)
        tid = task.id[:8]
        lines = [
            "```mermaid",
            "flowchart TD",
            f"    T{tid}[\"<b>{task.question[:50]}</b><br/><small>{task.status} | {task.created_at[:10]}</small>\"]",
        ]

        for i, b in enumerate(branches):
            bid = b.id[:8]
            b_style = {"taken": ":::taken", "dead_end": ":::dead", "blocked": ":::blocked"}.get(b.status, "")

            lines.append(f"    T{tid} --> B{bid}[\"<b>{b.description[:40]}</b><br/><small>Why: {b.reason[:30]}</small>\"]{b_style}")

            for d in store.list_decisions(branch_id=b.id):
                did = d.id[:8]
                lines.append(f"    B{bid} --> D{did}[\"{d.reasoning[:45]}<br/><small>v{d.version} | {d.created_at[:10]}</small>\"]")

                for o in store.list_outcomes(decision_id=d.id):
                    oid = o.id[:8]
                    o_style = {"dead_end": ":::dead", "taken": ":::taken", "blocked": ":::blocked"}.get(o.result, "")
                    o_label = {"dead_end": "DEAD END", "taken": "TAKEN", "blocked": "BLOCKED", "partial": "PARTIAL"}.get(o.result, o.result)
                    lines.append(f"    D{did} --> O{oid}[\"<b>{o_label}</b><br/>{o.evidence[:35]}<br/><small>Learned: {o.learned[:25]}</small>\"]{o_style}")

        lines.extend([
            "",
            "    classDef taken fill:#4caf50,color:#fff",
            "    classDef dead fill:#f44336,color:#fff",
            "    classDef blocked fill:#ff9800,color:#fff",
            "```",
        ])
        return "\n".join(lines)

    def head(self) -> str:
        store = self._get_store()
        h = store.get_head()
        if h is None:
            return "No active task (HEAD is empty)."
        return f"HEAD: {h.id[:8]}... — {h.question} [{h.status}]\nCreated: {h.created_at}"

    def head_clear(self) -> str:
        store = self._get_store()
        store.clear_head()
        return "HEAD cleared."

    def stage(self, question: str, session_id: str = "") -> str:
        store = self._get_store()
        store.stage_task(question, session_id)
        head = store.get_head()
        parts = [f"Staged: {question}"]
        if head:
            parts.append(f"Current HEAD: {head.question}")
            parts.append("Is this a NEW task or a continuation of HEAD?")
        return "\n".join(parts)

    def pending(self) -> str:
        store = self._get_store()
        staged = store.get_staged()
        if staged is None:
            return "No pending task candidates."
        lines = [f"Staged: {staged['question']}"]
        if staged.get("current_head"):
            store.init()
            h = store.read_task(staged["current_head"])
            if h:
                lines.append(f"Current HEAD: {h.question}")
                lines.append("Is this a NEW task or a continuation of HEAD?")
        return "\n".join(lines)

    def confirm(self) -> str:
        store = self._get_store()
        task_id = store.confirm_staged()
        if task_id is None:
            return "No staged candidate to confirm."
        return f"task: {task_id}"

    def reject(self) -> str:
        store = self._get_store()
        store.reject_staged()
        return "Staged candidate rejected."

    def recall(self, query: str, semantic: bool = False) -> str:
        store = self._get_store()
        matches = store.recall(query, semantic=semantic)
        if not matches:
            return "No matching tasks found."
        lines = [f"Found {len(matches)} task(s):\n"]
        for t in matches:
            lines.append(f"  Task: {t.id[:8]}... — {t.question}")
            lines.append(f"  Status: {t.status}  Created: {t.created_at}")
            branches = store.list_branches(t.id)
            if branches:
                lines.append(f"  Branches: {len(branches)}")
            lines.append("")
        return "\n".join(lines)

    def check(self, approach: str, semantic: bool = False) -> str:
        store = self._get_store()
        dead_ends = store.check_dead_ends(approach, semantic=semantic)
        if not dead_ends:
            return "No dead-end matches found. Approach is clear."
        lines = [f"WARNING: {len(dead_ends)} dead-end outcome(s) match this approach:\n"]
        for o in dead_ends:
            d = store.read_decision(o.decision_id)
            lines.append(f"  Result: {o.result}")
            lines.append(f"  Evidence: {o.evidence}")
            lines.append(f"  Learned: {o.learned}")
            if d:
                lines.append(f"  Decision: {d.reasoning}")
                b = store.read_branch(d.branch_id)
                if b:
                    lines.append(f"  Branch: {b.description}")
            lines.append(f"  Date: {o.created_at}")
            lines.append("")
        return "\n".join(lines)

    def diff(self, task_id: str) -> str:
        store = self._get_store()
        d = store.diff_task(task_id)
        if d is None:
            return "No diff available (single version)"
        return d

    def export(self, task_id: str, fmt: str = "adr") -> str:
        store = self._get_store()
        t = store.read_task(task_id)
        if t is None:
            return f"Error: Task {task_id} not found"
        if fmt == "adr":
            return self._export_adr(store, t)
        return f"Error: Unknown format '{fmt}'"

    def _export_adr(self, store, task) -> str:
        lines = [
            f"# ADR: {task.question}",
            "",
            f"**Status**: {task.status}",
            f"**Created**: {task.created_at}",
            f"**Task ID**: {task.id}",
            "",
            "## Context",
            f"{task.question}",
            "",
            "## Decision Tree",
            "",
        ]
        for b in store.list_branches(task.id):
            lines.append(f"### Branch: {b.description}")
            lines.append(f"- **Reason**: {b.reason}")
            lines.append(f"- **Status**: {b.status}")
            lines.append("")
            for d in store.list_decisions(branch_id=b.id):
                lines.append(f"**Decision**: {d.reasoning}")
                for o in store.list_outcomes(decision_id=d.id):
                    lines.append(f"- Result: **{o.result}**")
                    lines.append(f"  Evidence: {o.evidence}")
                    lines.append(f"  Learned: {o.learned}")
                lines.append("")
        return "\n".join(lines)


def create_server() -> FastMCP:
    """Create the activityTree MCP server with all tools registered."""
    mcp = FastMCP("activityTree")

    @mcp.tool()
    def atree_init(path: str = ".") -> str:
        """Initialize activityTree decision tracking store.

        Call this once at the start of a project or session.
        """
        state = _ToolState(path)
        return state.init()

    @mcp.tool()
    def atree_log_task(question: str, base: str = ".", session_id: str = "", task_id: str = "", status: str = "open") -> str:
        """Create a new task or update an existing one.

        Call this when the user asks a question that requires exploration,
        investigation, or research. Also call when the user confirms a staged
        task candidate. The task question should capture the core inquiry.

        Args:
            question: The research question or task description
            base: Project base path (default: current directory)
            session_id: Optional session identifier
            task_id: Optional existing task ID to update (leave empty for new)
            status: Task status - "open" or "closed" (default: "open")
        """
        state = _ToolState(base)
        return state.log_task(question, session_id, task_id, status)

    @mcp.tool()
    def atree_log_branch(description: str, reason: str, base: str = ".", task_id: str = "") -> str:
        """Record a new exploration branch under a task.

        Call this when you start exploring a new approach, hypothesis, or
        direction. Every time you try something different, log it as a branch.
        If task_id is empty, uses the current HEAD task.

        Args:
            description: What approach is being tried (e.g., "try small model routing")
            reason: Why this approach is worth exploring
            base: Project base path
            task_id: Override task ID (uses HEAD if empty)
        """
        state = _ToolState(base)
        return state.log_branch(description, reason, task_id)

    @mcp.tool()
    def atree_decide(branch_id: str, task_id: str, reasoning: str, base: str = ".") -> str:
        """Record a decision on a branch.

        Call this when you have evidence to choose a direction or abandon one.
        Every time you conclude "based on X, I'll do Y" — log it.

        Args:
            branch_id: The branch this decision applies to
            task_id: The parent task ID
            reasoning: Why this decision was made (include evidence)
            base: Project base path
        """
        state = _ToolState(base)
        return state.decide(branch_id, task_id, reasoning)

    @mcp.tool()
    def atree_outcome(decision_id: str, result: str, evidence: str, learned: str, base: str = ".") -> str:
        """Record the outcome of a decision.

        Call this when a branch concludes. Results: "dead_end" (wrong path),
        "taken" (chosen path), "blocked" (can't proceed), "partial" (some progress).

        ALWAYS record dead ends with what was learned — this prevents re-exploration.

        Args:
            decision_id: The decision this outcome applies to
            result: One of: dead_end, taken, blocked, partial
            evidence: What evidence led to this outcome
            learned: Key takeaway (critical for dead ends)
            base: Project base path
        """
        state = _ToolState(base)
        return state.outcome(decision_id, result, evidence, learned)

    @mcp.tool()
    def atree_show(task_id: str, tree: bool = False, base: str = ".") -> str:
        """Show task details and optionally its full decision tree.

        Use tree=True to see all branches, decisions, and outcomes.

        Args:
            task_id: Task ID to show
            tree: Whether to render the full decision tree
            base: Project base path
        """
        state = _ToolState(base)
        return state.show(task_id, tree)

    @mcp.tool()
    def atree_head(base: str = ".") -> str:
        """Check the current active task (HEAD).

        Call this at the start of a session to resume context, or when you
        need to know which task is currently active.

        Args:
            base: Project base path
        """
        state = _ToolState(base)
        return state.head()

    @mcp.tool()
    def atree_stage(question: str, base: str = ".", session_id: str = "") -> str:
        """Stage a potential task for user confirmation.

        The hook calls this automatically. You should check pending after
        receiving a user message and ask them to confirm or reject.

        Args:
            question: The detected potential task
            base: Project base path
            session_id: Optional session ID
        """
        state = _ToolState(base)
        return state.stage(question, session_id)

    @mcp.tool()
    def atree_pending(base: str = ".") -> str:
        """Check if there is a staged task candidate awaiting confirmation.

        Call this after receiving a user message to check if the hook staged
        a potential task. If there is a candidate, ask the user:
        "Is this a new task, a continuation of the current task, or dismiss?"

        Then call atree_confirm or atree_reject based on their answer.

        Args:
            base: Project base path
        """
        state = _ToolState(base)
        return state.pending()

    @mcp.tool()
    def atree_confirm(base: str = ".") -> str:
        """Confirm the staged task candidate. Creates the task and sets HEAD.

        Call this when the user confirms the staged task is a NEW separate task.

        Args:
            base: Project base path
        """
        state = _ToolState(base)
        return state.confirm()

    @mcp.tool()
    def atree_reject(base: str = ".") -> str:
        """Reject the staged task candidate. Clears without creating.

        Call this when the user says it's not a task, or it's a continuation
        of the current task (not a new one).

        Args:
            base: Project base path
        """
        state = _ToolState(base)
        return state.reject()

    @mcp.tool()
    def atree_recall(query: str, semantic: bool = False, base: str = ".") -> str:
        """Search past tasks by topic.

        Call this when starting a new topic to check if related work was done
        in a previous session.

        Args:
            query: Search terms
            semantic: Use semantic search (loads ~570MB model). Default: False (substring only)
            base: Project base path
        """
        state = _ToolState(base)
        return state.recall(query, semantic=semantic)

    @mcp.tool()
    def atree_check(approach: str, semantic: bool = False, base: str = ".") -> str:
        """Check if an approach matches any known dead ends.

        Call this BEFORE exploring a new approach to avoid re-exploring
        paths that were already tried and failed.

        Args:
            approach: Description of the approach to check
            semantic: Use semantic matching (loads ~570MB model). Default: False (substring only)
            base: Project base path
        """
        state = _ToolState(base)
        return state.check(approach, semantic=semantic)

    @mcp.tool()
    def atree_diff(task_id: str, base: str = ".") -> str:
        """Show diff between versions of a task.

        Args:
            task_id: Task ID to diff
            base: Project base path
        """
        state = _ToolState(base)
        return state.diff(task_id)

    @mcp.tool()
    def atree_export(task_id: str, fmt: str = "adr", base: str = ".") -> str:
        """Export a task as ADR markdown or PROV-O JSON-LD.

        Args:
            task_id: Task ID to export
            fmt: Format - "adr" or "prov"
            base: Project base path
        """
        state = _ToolState(base)
        return state.export(task_id, fmt)

    @mcp.tool()
    def atree_graph(task_id: str, fmt: str = "text", base: str = ".") -> str:
        """Render decision tree as a node graph.

        Shows HOW decisions were made, WHY (reasoning), and WHEN (timestamps).
        Formats: "text" (ASCII node diagram) or "mermaid" (renderable in markdown).

        Args:
            task_id: Task ID to visualize
            fmt: "text" for ASCII node graph, "mermaid" for diagram
            base: Project base path
        """
        state = _ToolState(base)
        return state.graph(task_id, fmt)

    return mcp


if __name__ == "__main__":
    server = create_server()
    server.run()
