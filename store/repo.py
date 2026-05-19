"""Git-backed store using GitPython for init, subprocess for plumbing.

Each node (Task/Branch/Decision/Outcome) is stored as a git blob.
Refs point to the latest commit for each entity.
Commits record state transitions with metadata.
"""

import json
import os
import subprocess

import git

try:
    import fcntl
    _HAS_FCNTL = True
except ImportError:
    _HAS_FCNTL = False


def _lock_file(f):
    if _HAS_FCNTL:
        fcntl.flock(f, fcntl.LOCK_EX)


def _unlock_file(f):
    if _HAS_FCNTL:
        fcntl.flock(f, fcntl.LOCK_UN)

from model import Task, Branch, Decision, Outcome

_LAST_BASE_FILE = os.path.expanduser("~/.cache/activitytree/last_base")


def resolve_base(cwd: str = ".") -> str:
    """Resolve the activityTree base directory.

    Priority:
      1. If cwd has .activitytree/ → use cwd
      2. If last_base file exists and points to a valid repo → use it
      3. Fall back to cwd
    """
    cwd = os.path.abspath(cwd)
    if os.path.isdir(os.path.join(cwd, ".activitytree")):
        return cwd
    if os.path.exists(_LAST_BASE_FILE):
        with open(_LAST_BASE_FILE) as f:
            last_base = f.read().strip()
        if last_base and os.path.isdir(os.path.join(last_base, ".activitytree")):
            return last_base
    return cwd


def save_last_base(base: str) -> None:
    """Persist base directory for cross-session / cross-directory continuity."""
    os.makedirs(os.path.dirname(_LAST_BASE_FILE), exist_ok=True)
    with open(_LAST_BASE_FILE, "w") as f:
        f.write(os.path.abspath(base))


class _CommitInfo:
    """Lightweight commit object for log_task."""

    def __init__(self, hexsha: str, message: str):
        self.hexsha = hexsha
        self.message = message


class ActivityStore:
    """Content-addressable store backed by a git repository."""

    def __init__(self, base_path: str):
        self.base_path = base_path
        self.repo_path = os.path.join(base_path, ".activitytree")
        self.repo: git.Repo | None = None

    def init(self) -> None:
        """Initialize a bare git repo for activity tracking."""
        os.makedirs(self.repo_path, exist_ok=True)
        if not os.path.isdir(os.path.join(self.repo_path, "objects")):
            self.repo = git.Repo.init(self.repo_path)
            self.repo.config_writer().set_value("user", "name", "activityTree").release()
            self.repo.config_writer().set_value("user", "email", "atree@local").release()
            readme = os.path.join(self.repo_path, "README")
            with open(readme, "w") as f:
                f.write("# activityTree decision provenance store\n")
            self.repo.index.add(["README"])
            self.repo.index.commit("init: activityTree store")
        else:
            self.repo = git.Repo(self.repo_path)

        os.makedirs(os.path.join(self.repo_path, "refs", "tasks"), exist_ok=True)
        os.makedirs(os.path.join(self.repo_path, "refs", "branches"), exist_ok=True)
        os.makedirs(os.path.join(self.repo_path, "refs", "decisions"), exist_ok=True)
        os.makedirs(os.path.join(self.repo_path, "refs", "outcomes"), exist_ok=True)

    def _git(self, *args: str, stdin_data: bytes | None = None) -> str:
        """Run a git plumbing command via subprocess. Returns stripped stdout."""
        result = subprocess.run(
            ["git", *args],
            input=stdin_data,
            capture_output=True,
            cwd=self.repo_path,
        )
        if result.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.decode().strip()}")
        return result.stdout.decode().strip()

    def _write_blob(self, content: str) -> str:
        """Write a blob to the git object store. Returns the SHA."""
        return self._git("hash-object", "-w", "--stdin", stdin_data=content.encode())

    def _read_blob(self, sha: str) -> str:
        """Read a blob from the git object store by SHA."""
        return self._git("cat-file", "-p", sha)

    def _commit_ref(self, ref_name: str, blob_sha: str, message: str) -> str:
        """Create a tree with the blob, commit it, and update the ref."""
        # mktree reads from stdin: "mode type sha\tname\n"
        tree_input = f"100644 blob {blob_sha}\tdata.json\n".encode()
        tree_sha = self._git("mktree", stdin_data=tree_input)

        # Get parent from ref file directly (not via git rev-parse,
        # since our refs live outside .git/refs/ in a non-bare repo)
        parent_args: list[str] = []
        ref_path = os.path.join(self.repo_path, ref_name)
        if os.path.exists(ref_path):
            with open(ref_path) as f:
                parent_args = ["-p", f.read().strip()]

        # commit-tree: tree first, then options
        commit_sha = self._git("commit-tree", tree_sha, "-m", message, *parent_args)

        # Update ref (with file lock for concurrent safety)
        ref_path = os.path.join(self.repo_path, ref_name)
        os.makedirs(os.path.dirname(ref_path), exist_ok=True)
        with open(ref_path, "w") as f:
            _lock_file(f)
            f.write(commit_sha)
            _unlock_file(f)

        return commit_sha

    def write_branch(self, branch: Branch) -> str:
        blob_sha = self._write_blob(branch.to_json())
        return self._commit_ref(
            f"refs/branches/{branch.id}",
            blob_sha,
            f"branch: {branch.description[:60]}",
        )

    def write_decision(self, decision: Decision) -> str:
        blob_sha = self._write_blob(decision.to_json())
        return self._commit_ref(
            f"refs/decisions/{decision.id}",
            blob_sha,
            f"decision v{decision.version}: {decision.reasoning[:50]}",
        )

    def write_outcome(self, outcome: Outcome) -> str:
        blob_sha = self._write_blob(outcome.to_json())
        return self._commit_ref(
            f"refs/outcomes/{outcome.id}",
            blob_sha,
            f"outcome: {outcome.result}",
        )

    def read_task(self, task_id: str) -> Task | None:
        return self._read_ref(f"refs/tasks/{task_id}", Task)

    def read_branch(self, branch_id: str) -> Branch | None:
        return self._read_ref(f"refs/branches/{branch_id}", Branch)

    def read_decision(self, decision_id: str) -> Decision | None:
        return self._read_ref(f"refs/decisions/{decision_id}", Decision)

    def read_outcome(self, outcome_id: str) -> Outcome | None:
        return self._read_ref(f"refs/outcomes/{outcome_id}", Outcome)

    def _read_ref(self, ref_name: str, cls):
        """Read the latest blob from a ref and deserialize."""
        ref_path = os.path.join(self.repo_path, ref_name)
        if not os.path.exists(ref_path):
            return None
        with open(ref_path) as f:
            commit_sha = f.read().strip()

        # ls-tree on commit returns: "100644 blob <sha>\tdata.json"
        tree_line = self._git("ls-tree", commit_sha)
        blob_sha = tree_line.split()[2]
        content = self._read_blob(blob_sha)
        return cls.from_json(content)

    def log_task(self, task_id: str) -> list:
        """Get commit history for a task."""
        ref_path = os.path.join(self.repo_path, f"refs/tasks/{task_id}")
        if not os.path.exists(ref_path):
            return []
        with open(ref_path) as f:
            commit_sha = f.read().strip()

        log_output = self._git("log", "--format=%H %s", commit_sha)
        if not log_output:
            return []

        commits = []
        for line in log_output.split("\n"):
            sha, _, msg = line.partition(" ")
            if sha:
                commits.append(_CommitInfo(sha, msg))
        return commits

    def diff_task(self, task_id: str) -> str | None:
        """Get diff between first and latest version of a task."""
        commits = self.log_task(task_id)
        if len(commits) < 2:
            return None
        return self._git("diff", commits[1].hexsha, commits[0].hexsha)

    def list_tasks(self) -> list[Task]:
        """List all tasks."""
        return self._list_refs("refs/tasks", Task)

    def list_branches(self, task_id: str | None = None) -> list[Branch]:
        """List branches, optionally filtered by task_id."""
        branches = self._list_refs("refs/branches", Branch)
        if task_id:
            branches = [b for b in branches if b.task_id == task_id]
        return branches

    def list_decisions(self, branch_id: str | None = None, task_id: str | None = None) -> list[Decision]:
        """List decisions, optionally filtered."""
        decisions = self._list_refs("refs/decisions", Decision)
        if branch_id:
            decisions = [d for d in decisions if d.branch_id == branch_id]
        if task_id:
            decisions = [d for d in decisions if d.task_id == task_id]
        return decisions

    def list_outcomes(self, decision_id: str | None = None) -> list[Outcome]:
        """List outcomes, optionally filtered by decision_id."""
        outcomes = self._list_refs("refs/outcomes", Outcome)
        if decision_id:
            outcomes = [o for o in outcomes if o.decision_id == decision_id]
        return outcomes

    def _list_refs(self, ref_dir: str, cls):
        """List all entities in a ref directory."""
        dir_path = os.path.join(self.repo_path, ref_dir)
        if not os.path.isdir(dir_path):
            return []
        results = []
        for name in os.listdir(dir_path):
            ref_path = os.path.join(dir_path, name)
            if os.path.isfile(ref_path):
                entity = self._read_ref(f"{ref_dir}/{name}", cls)
                if entity is not None:
                    results.append(entity)
        return results

    def recall(self, query: str, semantic: bool = True) -> list[Task]:
        """Search tasks by content. Uses semantic search when available."""
        if semantic:
            try:
                from search import semantic_recall
                return semantic_recall(self, query)
            except ImportError:
                pass
        # Fallback: substring search
        return self._substring_recall(query)

    def _substring_recall(self, query: str) -> list[Task]:
        """Substring-only recall (fallback when sentence-transformers unavailable)."""
        matches: list[Task] = []
        for task in self.list_tasks():
            if query.lower() in task.question.lower():
                matches.append(task)
                continue
            try:
                self._git("grep", "-l", query, "refs/tasks/" + task.id, "--", "data.json")
                matches.append(task)
            except RuntimeError:
                pass
        return matches

    def check_dead_ends(self, query: str, semantic: bool = True) -> list[Outcome]:
        """Check dead ends. Uses semantic search when available."""
        if semantic:
            try:
                from search import semantic_check_dead_ends
                return semantic_check_dead_ends(self, query)
            except ImportError:
                pass
        # Fallback: substring search
        return self._substring_check_dead_ends(query)

    def _substring_check_dead_ends(self, query: str) -> list[Outcome]:
        """Substring-only dead-end check (fallback)."""
        results = []
        for outcome in self.list_outcomes():
            if outcome.result == "dead_end":
                decision = self.read_decision(outcome.decision_id)
                if decision:
                    branch = self.read_branch(decision.branch_id)
                    search_text = f"{outcome.evidence} {outcome.learned}"
                    if branch:
                        search_text += f" {branch.description} {branch.reason}"
                    if query.lower() in search_text.lower():
                        results.append(outcome)
        return results

    # --- HEAD ref tracking ---

    def get_head(self) -> Task | None:
        """Get the current HEAD task (active task). Returns None if no open task."""
        head_path = os.path.join(self.repo_path, "HEAD")
        if not os.path.exists(head_path):
            return None
        with open(head_path) as f:
            task_id = f.read().strip()
        if not task_id:
            return None
        task = self.read_task(task_id)
        # If HEAD task is closed, auto-clear
        if task and task.status != "open":
            self.clear_head()
            return None
        return task

    def set_head(self, task_id: str) -> None:
        """Set HEAD to point to a specific task."""
        head_path = os.path.join(self.repo_path, "HEAD")
        with open(head_path, "w") as f:
            f.write(task_id)

    def clear_head(self) -> None:
        """Clear the HEAD ref."""
        head_path = os.path.join(self.repo_path, "HEAD")
        if os.path.exists(head_path):
            with open(head_path, "w") as f:
                f.write("")

    def _update_head_if_needed(self, task: Task) -> None:
        """Update HEAD when a new open task is written."""
        if task.status == "open":
            self.set_head(task.id)
        elif self.get_head() is not None and self.get_head().id == task.id:
            self.clear_head()

    # --- Staged candidate (for LLM confirmation) ---

    _STAGED_FILE = "staged.json"

    def get_staged(self) -> dict | None:
        """Get the staged task candidate awaiting confirmation."""
        staged_path = os.path.join(self.repo_path, self._STAGED_FILE)
        if not os.path.exists(staged_path):
            return None
        with open(staged_path) as f:
            content = f.read().strip()
        if not content:
            return None
        return json.loads(content)

    def stage_task(self, question: str, session_id: str = "") -> dict:
        """Stage a task candidate. Does NOT create the task yet."""
        staged = {
            "question": question,
            "session_id": session_id,
            "current_head": None,
        }
        head = self.get_head()
        if head:
            staged["current_head"] = head.id
        staged_path = os.path.join(self.repo_path, self._STAGED_FILE)
        with open(staged_path, "w") as f:
            _lock_file(f)
            json.dump(staged, f)
            _unlock_file(f)
        return staged

    def confirm_staged(self) -> str | None:
        """Confirm the staged candidate: create the task and set HEAD."""
        staged = self.get_staged()
        if staged is None:
            return None
        t = Task(question=staged["question"], session_id=staged.get("session_id", ""))
        self.write_task(t)
        self._update_head_if_needed(t)
        self._clear_staged()
        return t.id

    def reject_staged(self) -> None:
        """Reject the staged candidate: clear without creating."""
        self._clear_staged()

    def _clear_staged(self) -> None:
        staged_path = os.path.join(self.repo_path, self._STAGED_FILE)
        if os.path.exists(staged_path):
            with open(staged_path, "w") as f:
                f.write("")

    # Override write_task to update HEAD
    def write_task(self, task: Task) -> str:
        """Write a task blob, update its ref, and update HEAD."""
        blob_sha = self._write_blob(task.to_json())
        commit_sha = self._commit_ref(
            f"refs/tasks/{task.id}",
            blob_sha,
            f"task: {task.question[:60]}",
        )
        self._update_head_if_needed(task)
        return commit_sha
