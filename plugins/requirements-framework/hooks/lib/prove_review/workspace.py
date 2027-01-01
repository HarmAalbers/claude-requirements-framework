"""Git side of a review: what to review, and throwaway checkouts to work in."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

# Installed packages a fresh checkout lacks; linked in so the project's tests can run.
DEPENDENCY_DIRS = ("node_modules", ".venv", "venv", "vendor")
_IDENTITY = {
    f"GIT_{role}_{key}": value
    for role in ("AUTHOR", "COMMITTER")
    for key, value in (("NAME", "prove-review"), ("EMAIL", "prove-review@localhost"))
}


class TargetError(ValueError):
    """The requested change cannot be resolved."""


@dataclass(frozen=True)
class Target:
    repo: Path
    base_sha: str
    head_sha: str


def git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace",
        env={**os.environ, **(env or {})},
    )
    if done.returncode:
        raise TargetError(done.stderr.strip() or f"git {args[0]} failed")
    return done.stdout


def _sha(repo: Path, ref: str) -> str:
    return git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options",
               f"{ref}^{{commit}}").strip() if ref else ""


def _snapshot_working_tree(repo: Path) -> str:
    """A commit of the working tree, new files included, without touching index or branch."""
    head = _sha(repo, "HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index"), **_IDENTITY}
        git(repo, "read-tree", "HEAD", env=env)
        git(repo, "add", "-A", env=env)
        tree = git(repo, "write-tree", env=env).strip()
        if tree == git(repo, "rev-parse", "HEAD^{tree}").strip():
            return head
        return git(repo, "commit-tree", tree, "-p", head, "-m", "uncommitted work",
                   env=env).strip()


def resolve_target(repo: Path, scope: str, default_base: str) -> Target:
    """Scope is empty (branch plus uncommitted work), `a..b`, a PR number or a branch."""
    top = Path(git(repo, "rev-parse", "--show-toplevel").strip())
    try:
        if ".." in scope:
            base, _, head = scope.replace("...", "..").partition("..")
            return Target(top, _sha(top, base), _sha(top, head or "HEAD"))
        if scope.isdigit():
            git(top, "fetch", "--quiet", "origin", f"pull/{scope}/head")
            head_sha = _sha(top, "FETCH_HEAD")
        else:
            head_sha = _sha(top, scope) if scope else _snapshot_working_tree(top)
        base_sha = git(top, "merge-base", _sha(top, default_base), head_sha).strip()
    except TargetError as e:
        raise TargetError(f"cannot resolve '{scope or default_base}': {e}") from e
    return Target(top, base_sha, head_sha)


def read_diff(target: Target) -> str:
    return git(target.repo, "diff", "--no-color", "--no-ext-diff", "-U12", "-M",
               target.base_sha, target.head_sha)


@contextmanager
def checkout(repo: Path, sha: str) -> Iterator[Path]:
    """A private clone at `sha`, without remotes, removed afterwards."""
    root = Path(tempfile.mkdtemp(prefix="prove-review-"))
    path = root / "code"
    try:
        git(repo, "clone", "--quiet", "--shared", "--no-checkout", str(repo), str(path))
        git(path, "remote", "remove", "origin")
        git(path, "-c", "advice.detachedHead=false", "checkout", "--quiet", sha)
        _link_dependencies(repo, path)
        yield path
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _link_dependencies(repo: Path, path: Path) -> None:
    exclude = path / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open("a") as f:
        f.write("\n" + "\n".join(DEPENDENCY_DIRS) + "\n")
    for name in DEPENDENCY_DIRS:
        source = repo / name
        if source.is_dir() and not (path / name).exists():
            (path / name).symlink_to(source.resolve(), target_is_directory=True)


def reset(path: Path, sha: str) -> None:
    """Undo every edit in a checkout, keeping ignored files such as installed packages."""
    git(path, "-c", "advice.detachedHead=false", "checkout", "--quiet", "--force", sha)
    git(path, "clean", "-fdq")
