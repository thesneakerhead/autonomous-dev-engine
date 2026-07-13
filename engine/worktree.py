"""Isolated build sandboxes via `git worktree`.

The single most important safety property of the engine: an agent NEVER edits the
live checkout. Every build happens in a throwaway worktree branched off the base
commit, so a broken or half-finished build can't affect the running app and a
dirty live tree can't block the engine. If verification fails, the whole worktree
is discarded.
"""
import shutil
import subprocess
import tempfile


def _git(repo, *args, check=True):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=check)


def base_commit(repo, base="main"):
    """Resolve the base branch to a concrete commit (so the build is reproducible)."""
    return _git(repo, "rev-parse", base).stdout.strip()


def create(repo, branch, base="main"):
    """Add a worktree on a new branch off `base`; return its path."""
    path = tempfile.mkdtemp(prefix="devbuild-")
    _git(repo, "worktree", "add", "-b", branch, path, base)
    return path


def has_changes(path):
    return bool(_git(path, "status", "--porcelain").stdout.strip())


def commit_all(path, message):
    _git(path, "add", "-A")
    _git(path, "commit", "-m", message)


def diffstat(path, base="main"):
    out = _git(path, "diff", "--stat", f"{base}...HEAD", check=False).stdout.strip()
    return out.splitlines()[-1].strip() if out else "no changes"


def remove(repo, path):
    """Tear down the worktree and delete its branch bookkeeping."""
    _git(repo, "worktree", "remove", "--force", path, check=False)
    shutil.rmtree(path, ignore_errors=True)
    _git(repo, "worktree", "prune", check=False)


def merge_branch(repo, branch, base="main"):
    """Merge an approved branch into base. Returns (ok, detail). A non-clean merge
    (base moved under the branch) is aborted, signalling a rebuild is needed."""
    _git(repo, "checkout", base, check=False)
    r = _git(repo, "merge", "--no-ff", "-m", f"Merge {branch}", branch, check=False)
    if r.returncode != 0:
        _git(repo, "merge", "--abort", check=False)
        return False, (r.stdout + r.stderr).strip()[:300]
    return True, "merged"
