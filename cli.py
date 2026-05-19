"""CLI for activityTree — git for decisions.

Commands:
    atree init [PATH]             Initialize activityTree store
    atree log task QUESTION       Create/update a task
    atree log branch DESC         Create a branch under a task
    atree decide                  Record a decision on a branch
    atree outcome                 Record outcome of a decision
    atree show TASK_ID            Show task details (use --tree for full tree)
    atree diff TASK_ID            Show diff between versions
    atree export TASK_ID          Export as ADR or PROV-O
    atree recall QUERY            Search tasks by topic
    atree check APPROACH          Check if approach is a known dead end
    atree query                   Structured query across all tasks
"""

import json
import os

import click

from store import ActivityStore
from model import Task, Branch, Decision, Outcome


def _store(cwd: str = ".", must_exist: bool = True) -> ActivityStore:
    from store import resolve_base
    base = resolve_base(cwd)
    store = ActivityStore(base)
    if must_exist and not os.path.isdir(store.repo_path):
        raise click.ClickException("activityTree not initialized. Run `atree init` first.")
    if store.repo is None:
        store.init()
    return store


@click.group()
def cli():
    """activityTree — git for decisions."""


@cli.command()
@click.argument("path", default=".")
def init(path: str):
    """Initialize activityTree store in PATH."""
    store = ActivityStore(path)
    store.init()
    click.echo(f"Initialized activityTree in {store.repo_path}")


@cli.group()
def log():
    """Log entities (tasks, branches, decisions, outcomes)."""


@log.command("task")
@click.argument("question")
@click.option("--session", default=None, help="Session ID")
@click.option("--task-id", default=None, help="Existing task ID to update")
@click.option("--status", default="open", help="Task status")
@click.option("--base", default=".", help="Project base path")
def log_task(question: str, session: str | None, task_id: str | None, status: str, base: str):
    """Create or update a task."""
    store = _store(base)
    if task_id:
        t = store.read_task(task_id)
        if t is None:
            raise click.ClickException(f"Task {task_id} not found")
        t.question = question
        t.status = status
    else:
        t = Task(question=question, session_id=session or "")

    store.write_task(t)
    click.echo(f"task: {t.id}")


@log.command("branch")
@click.argument("description")
@click.option("--task", "task_id", required=True, help="Parent task ID")
@click.option("--reason", required=True, help="Why this branch is explored")
@click.option("--base", default=".", help="Project base path")
def log_branch(description: str, task_id: str, reason: str, base: str):
    """Create a branch under a task."""
    store = _store(base)
    t = store.read_task(task_id)
    if t is None:
        raise click.ClickException(f"Task {task_id} not found")

    b = Branch(task_id=task_id, description=description, reason=reason)
    store.write_branch(b)
    click.echo(f"branch: {b.id}")


@cli.command()
@click.option("--branch", "branch_id", required=True, help="Branch ID")
@click.option("--task", "task_id", required=True, help="Task ID")
@click.option("--reasoning", required=True, help="Why this decision was made")
@click.option("--base", default=".", help="Project base path")
def decide(branch_id: str, task_id: str, reasoning: str, base: str):
    """Record a decision on a branch."""
    store = _store(base)
    b = store.read_branch(branch_id)
    if b is None:
        raise click.ClickException(f"Branch {branch_id} not found")

    d = Decision(branch_id=branch_id, task_id=task_id, reasoning=reasoning)
    store.write_decision(d)
    click.echo(f"decision: {d.id}")


@cli.command()
@click.option("--decision", "decision_id", required=True, help="Decision ID")
@click.option("--result", required=True, help="Result (dead_end, taken, blocked, partial)")
@click.option("--evidence", required=True, help="Evidence for this outcome")
@click.option("--learned", required=True, help="What was learned")
@click.option("--base", default=".", help="Project base path")
def outcome(decision_id: str, result: str, evidence: str, learned: str, base: str):
    """Record outcome of a decision."""
    store = _store(base)
    d = store.read_decision(decision_id)
    if d is None:
        raise click.ClickException(f"Decision {decision_id} not found")

    o = Outcome(decision_id=decision_id, result=result, evidence=evidence, learned=learned)
    store.write_outcome(o)
    click.echo(f"outcome: {o.id}")


@cli.command()
@click.argument("task_id")
@click.option("--tree", is_flag=True, help="Show full decision tree")
@click.option("--base", default=".", help="Project base path")
def show(task_id: str, tree: bool, base: str):
    """Show task details and optionally its decision tree."""
    store = _store(base)
    t = store.read_task(task_id)
    if t is None:
        raise click.ClickException(f"Task {task_id} not found")

    click.echo(f"Task: {t.id}")
    click.echo(f"Question: {t.question}")
    click.echo(f"Status: {t.status}")
    click.echo(f"Created: {t.created_at}")
    if t.session_id:
        click.echo(f"Session: {t.session_id}")

    if tree:
        _render_tree(store, t)


def _render_tree(store: ActivityStore, task: Task):
    """Render ASCII decision tree for a task."""
    branches = store.list_branches(task.id)
    if not branches:
        click.echo("\n  (no branches)")
        return

    click.echo("")
    for b in branches:
        status_icon = {"explored": "~", "taken": "+", "dead_end": "x", "blocked": "!"}.get(
            b.status, "?"
        )
        click.echo(f"  [{status_icon}] Branch: {b.description}")
        click.echo(f"      Reason: {b.reason}")

        decisions = store.list_decisions(branch_id=b.id)
        for d in decisions:
            click.echo(f"      Decision: {d.reasoning[:80]}")
            outcomes = store.list_outcomes(decision_id=d.id)
            for o in outcomes:
                click.echo(f"      Outcome: {o.result} — {o.evidence[:60]}")
                click.echo(f"        Learned: {o.learned[:60]}")


@cli.command()
@click.argument("task_id")
@click.option("--base", default=".", help="Project base path")
def diff(task_id: str, base: str):
    """Show diff between task versions."""
    store = _store(base)
    d = store.diff_task(task_id)
    if d is None:
        click.echo("No diff available (single version)")
    else:
        click.echo(d)


@cli.command()
@click.argument("task_id")
@click.option("--format", "fmt", type=click.Choice(["adr", "prov"]), required=True)
@click.option("--base", default=".", help="Project base path")
def export(task_id: str, fmt: str, base: str):
    """Export task as ADR markdown or W3C PROV-O JSON-LD."""
    store = _store(base)
    t = store.read_task(task_id)
    if t is None:
        raise click.ClickException(f"Task {task_id} not found")

    if fmt == "adr":
        click.echo(_export_adr(store, t))
    elif fmt == "prov":
        click.echo(_export_prov(store, t))


def _export_adr(store: ActivityStore, task: Task) -> str:
    """Export as Architecture Decision Record markdown."""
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


def _export_prov(store: ActivityStore, task: Task) -> str:
    """Export as W3C PROV-O JSON-LD."""
    entities = []
    activities = []
    agents = []

    task_uri = f"atree:task:{task.id}"
    entities.append({"@id": task_uri, "@type": "prov:Entity", "question": task.question})

    for b in store.list_branches(task.id):
        branch_uri = f"atree:branch:{b.id}"
        entities.append({
            "@id": branch_uri,
            "@type": "prov:Entity",
            "description": b.description,
            "reason": b.reason,
            "wasDerivedFrom": task_uri,
        })

        for d in store.list_decisions(branch_id=b.id):
            dec_uri = f"atree:decision:{d.id}"
            activities.append({
                "@id": dec_uri,
                "@type": "prov:Activity",
                "reasoning": d.reasoning,
                "used": branch_uri,
                "wasInformedBy": task_uri,
            })

            for o in store.list_outcomes(decision_id=d.id):
                out_uri = f"atree:outcome:{o.id}"
                entities.append({
                    "@id": out_uri,
                    "@type": "prov:Entity",
                    "result": o.result,
                    "evidence": o.evidence,
                    "learned": o.learned,
                    "wasGeneratedBy": dec_uri,
                })

    doc = {
        "@context": "http://www.w3.org/ns/prov.jsonld",
        "@id": f"atree:task:{task.id}",
        "entity": entities,
        "activity": activities,
        "agent": agents,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False)


@cli.command()
@click.argument("query")
@click.option("--base", default=".", help="Project base path")
def recall(query: str, base: str):
    """Search tasks by topic."""
    store = _store(base)
    matches = store.recall(query)
    if not matches:
        click.echo("No matching tasks found.")
        return

    click.echo(f"Found {len(matches)} task(s):\n")
    for t in matches:
        click.echo(f"  Task: {t.id[:8]}... — {t.question}")
        click.echo(f"  Status: {t.status}  Created: {t.created_at}")
        branches = store.list_branches(t.id)
        if branches:
            click.echo(f"  Branches: {len(branches)}")
        click.echo("")


@cli.command()
@click.argument("approach")
@click.option("--base", default=".", help="Project base path")
def check(approach: str, base: str):
    """Check if an approach matches any known dead ends."""
    store = _store(base)
    dead_ends = store.check_dead_ends(approach)
    if not dead_ends:
        click.echo("No dead-end matches found. Approach is clear.")
        return

    click.echo(f"WARNING: {len(dead_ends)} dead-end outcome(s) match this approach:\n")
    for o in dead_ends:
        d = store.read_decision(o.decision_id)
        click.echo(f"  Result: {o.result}")
        click.echo(f"  Evidence: {o.evidence}")
        click.echo(f"  Learned: {o.learned}")
        if d:
            click.echo(f"  Decision: {d.reasoning}")
            b = store.read_branch(d.branch_id)
            if b:
                click.echo(f"  Branch: {b.description}")
        click.echo(f"  Date: {o.created_at}")
        click.echo("")


@cli.command()
@click.option("--outcome", "outcome_filter", default=None, help="Filter by outcome result")
@click.option("--since", default=None, help="Filter by date (YYYY-MM-DD)")
@click.option("--session", default=None, help="Filter by session ID")
@click.option("--base", default=".", help="Project base path")
def query(outcome_filter: str | None, since: str | None, session: str | None, base: str):
    """Structured query across all tasks."""
    store = _store(base)
    tasks = store.list_tasks()

    if session:
        tasks = [t for t in tasks if t.session_id == session]

    if since:
        tasks = [t for t in tasks if t.created_at >= since]

    for t in tasks:
        show_task = True
        if outcome_filter:
            has_matching_outcome = False
            for b in store.list_branches(t.id):
                for d in store.list_decisions(branch_id=b.id):
                    for o in store.list_outcomes(decision_id=d.id):
                        if o.result == outcome_filter:
                            has_matching_outcome = True
            if not has_matching_outcome:
                show_task = False

        if show_task:
            click.echo(f"Task: {t.id[:8]}... — {t.question} [{t.status}]")
            for b in store.list_branches(t.id):
                click.echo(f"  Branch: {b.description} ({b.status})")
                for d in store.list_decisions(branch_id=b.id):
                    click.echo(f"    Decision: {d.reasoning[:60]}")
                    for o in store.list_outcomes(decision_id=d.id):
                        click.echo(f"    Outcome: {o.result} — {o.evidence[:40]}")
            click.echo("")


@cli.command()
@click.option("--set", "set_task", default=None, help="Set HEAD to this task ID")
@click.option("--clear", is_flag=True, help="Clear HEAD ref")
@click.option("--base", default=".", help="Project base path")
def head(set_task: str | None, clear: bool, base: str):
    """Show or manage the current HEAD task."""
    store = _store(base)
    if clear:
        store.clear_head()
        click.echo("HEAD cleared.")
        return
    if set_task:
        t = store.read_task(set_task)
        if t is None:
            raise click.ClickException(f"Task {set_task} not found")
        store.set_head(set_task)
        click.echo(f"HEAD set to: {t.question}")
        return

    h = store.get_head()
    if h is None:
        click.echo("No active task (HEAD is empty).")
    else:
        click.echo(f"HEAD: {h.id[:8]}... — {h.question} [{h.status}]")
        click.echo(f"Created: {h.created_at}")


@cli.command()
@click.option("--base", default=".", help="Project base path")
def pending(base: str):
    """Show staged task candidate awaiting confirmation."""
    store = _store(base)
    staged = store.get_staged()
    if staged is None:
        click.echo("No pending task candidates.")
        return

    click.echo(f"Staged: {staged['question']}")
    if staged.get("current_head"):
        h = store.read_task(staged["current_head"])
        if h:
            click.echo(f"Current HEAD: {h.question}")
            click.echo("")
            click.echo("Is this a NEW task or a continuation of HEAD?")


@cli.command("confirm")
@click.option("--base", default=".", help="Project base path")
def confirm_staged(base: str):
    """Confirm the staged task candidate."""
    store = _store(base)
    task_id = store.confirm_staged()
    if task_id is None:
        click.echo("No staged candidate to confirm.")
        return
    click.echo(f"task: {task_id}")


@cli.command("reject")
@click.option("--base", default=".", help="Project base path")
def reject_staged(base: str):
    """Reject the staged task candidate."""
    store = _store(base)
    store.reject_staged()
    click.echo("Staged candidate rejected.")


@cli.command()
@click.argument("task_id")
@click.option("--format", "fmt", type=click.Choice(["text", "mermaid"]), default="text", help="Output format")
@click.option("--base", default=".", help="Project base path")
def graph(task_id: str, fmt: str, base: str):
    """Render decision tree as a node graph.

    Shows HOW decisions were made, WHY (reasoning), and WHEN (timestamps).

    Formats:
      text   ASCII node diagram (default)
      mermaid Mermaid flowchart (renderable in GitHub, VS Code, markdown)
    """
    from mcp_server import _ToolState
    store = _store(base)
    t = store.read_task(task_id)
    if t is None:
        raise click.ClickException(f"Task {task_id} not found")
    state = _ToolState(base)
    click.echo(state.graph(task_id, fmt))


@cli.command()
@click.option("--base", default=".", help="Project base path")
def resume(base: str):
    """Resume last session: show HEAD, staged tasks, and last activity."""
    from store import resolve_base, save_last_base
    resolved = resolve_base(base)
    store = _store(resolved)
    save_last_base(resolved)

    click.echo(f"activityTree: {resolved}")
    h = store.get_head()
    if h:
        click.echo(f"HEAD: {h.id[:8]}... — {h.question} [{h.status}]")
    else:
        click.echo("HEAD: (none)")

    staged = store.get_staged()
    if staged:
        click.echo(f"Staged: {staged['question'][:60]}")

    tasks = store.list_tasks()
    click.echo(f"Tasks: {len(tasks)}")
    if tasks:
        latest = tasks[-1]
        click.echo(f"Latest: {latest.id[:8]}... — {latest.question[:50]}")


if __name__ == "__main__":
    cli()
