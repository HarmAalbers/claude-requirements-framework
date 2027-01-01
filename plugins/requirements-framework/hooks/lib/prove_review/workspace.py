"""Git side of a review: what to review, and throwaway checkouts to work in."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

# Installed packages a fresh checkout lacks; copied in so the project's tests can run.
DEPENDENCY_DIRS = ("node_modules", ".venv", "venv", "vendor")
# The user's own diff settings would give patches that `git apply` cannot read.
_PLAIN_DIFF = ("-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false",
               "-c", "core.quotePath=false", "-c", "advice.detachedHead=false")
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


def encode(text: str) -> bytes:
    """Undo `decode`, byte for byte."""
    return text.encode(errors="surrogateescape")


def decode(data: bytes) -> str:
    """Text that keeps line endings and undecodable bytes, so patches stay exact."""
    return data.decode(errors="surrogateescape")


def git(cwd: Path, *args: str, env: dict[str, str] | None = None, stdin: str = "") -> str:
    done = subprocess.run(["git", *_PLAIN_DIFF, *args], cwd=cwd, capture_output=True,
                          input=encode(stdin), env={**os.environ, **(env or {})})
    if done.returncode:
        reason = done.stderr.decode(errors="replace").strip()
        raise TargetError(reason or f"git {args[0]} failed")
    return decode(done.stdout)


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


def top_level(repo: Path) -> Path:
    return Path(git(repo, "rev-parse", "--show-toplevel").strip())


def resolve_target(repo: Path, scope: str, default_base: str) -> Target:
    """Scope is empty (branch plus uncommitted work), `a..b`, `a...b`, a PR number or a branch."""
    top = top_level(repo)
    try:
        if ".." in scope:
            base, dots, head = re.fullmatch(r"(.*?)(\.{2,3})(.*)", scope).groups()
            base_sha, head_sha = _sha(top, base or "HEAD"), _sha(top, head or "HEAD")
            if dots == "...":
                base_sha = git(top, "merge-base", base_sha, head_sha).strip()
            return Target(top, base_sha, head_sha)
        if re.fullmatch(r"#?\d+", scope):
            git(top, "fetch", "--quiet", "origin", f"pull/{scope.lstrip('#')}/head")
            head_sha = _sha(top, "FETCH_HEAD")
        else:
            head_sha = _sha(top, scope) if scope else _snapshot_working_tree(top)
        base_sha = git(top, "merge-base", _sha(top, default_base), head_sha).strip()
    except TargetError as e:
        raise TargetError(f"cannot resolve '{scope or default_base}': {e}") from e
    return Target(top, base_sha, head_sha)


def read_diff(target: Target) -> str:
    diff = git(target.repo, "diff", "--no-color", "--no-ext-diff", "-U12", "-M",
               target.base_sha, target.head_sha)
    return encode(diff).decode(errors="replace")


@contextmanager
def checkout(repo: Path, sha: str) -> Iterator[Path]:
    """A private copy at `sha`, without remotes, removed afterwards."""
    root = Path(tempfile.mkdtemp(prefix="prove-review-")).resolve()
    path = root / "code"
    try:
        git(root, "init", "--quiet", str(path))
        _borrow_objects(repo, path)
        git(path, "checkout", "--quiet", "--detach", sha)
        _copy_dependencies(repo, path)
        yield path
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _borrow_objects(repo: Path, path: Path) -> None:
    """Read history from the user's repo in place. Unlike a clone, this works if it is shallow."""
    common = (repo / git(repo, "rev-parse", "--git-common-dir").strip()).resolve()
    (path / ".git" / "objects" / "info" / "alternates").write_text(f"{common / 'objects'}\n")
    if (common / "shallow").exists():
        shutil.copy(common / "shallow", path / ".git" / "shallow")


def _copy_dependencies(repo: Path, path: Path) -> None:
    exclude = path / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open("a") as f:
        f.write("\n" + "\n".join(DEPENDENCY_DIRS) + "\n")
    for name in DEPENDENCY_DIRS:
        if (repo / name).is_dir() and not (path / name).exists():
            _copy_tree(repo / name, path / name)
            if (path / name / "bin").is_dir() or name.endswith("venv"):
                _repoint(path / name, str(repo), str(path))


def _copy_tree(source: Path, target: Path) -> None:
    """Copy without duplicating file contents where the file system allows it."""
    flags = "-cR" if sys.platform == "darwin" else "-al"
    if subprocess.run(["cp", flags, str(source), str(target)], capture_output=True).returncode:
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target, symlinks=True)


def _repoint(venv: Path, old: str, new: str) -> None:
    """Make scripts and editable installs in a copied virtualenv refer to the checkout."""
    for pattern in ("bin/*", "**/site-packages/*.pth", "**/site-packages/__editable__*.py"):
        for file in venv.glob(pattern):
            if file.is_symlink() or not file.is_file():
                continue
            content = file.read_bytes()
            if old.encode() in content and b"\0" not in content:
                mode = file.stat().st_mode
                file.unlink()  # it may share its contents with the user's own file
                file.write_bytes(content.replace(old.encode(), new.encode()))
                file.chmod(mode)


def reset(path: Path, sha: str) -> None:
    """Undo every edit in a checkout, keeping ignored files such as installed packages."""
    git(path, "checkout", "--quiet", "--force", "--detach", sha)
    git(path, "clean", "-fdq")


class CheckoutPool:
    """Lends out checkouts and takes them back, so what one proof installs or builds serves the next."""

    def __init__(self, repo: Path, sha: str):
        self._repo, self._sha = repo, sha
        self._idle: list[Path] = []
        self._made = ExitStack()
        self._lock = threading.Lock()

    def __enter__(self) -> CheckoutPool:
        return self

    def __exit__(self, *_error: object) -> None:
        self._made.close()

    @contextmanager
    def lend(self) -> Iterator[Path]:
        path = self._reuse() or self._make()
        try:
            yield path
        finally:
            with self._lock:
                self._idle.append(path)

    def _reuse(self) -> Path | None:
        """An idle checkout without the last user's edits, or None if there is none fit for use."""
        while True:
            with self._lock:
                if not self._idle:
                    return None
                path = self._idle.pop()
            try:
                reset(path, self._sha)
                return path
            except (TargetError, OSError):
                continue  # left broken, such as by a killed git; the pool still removes it

    def _make(self) -> Path:
        new = checkout(self._repo, self._sha)
        path = new.__enter__()
        with self._lock:
            self._made.push(new)
        return path
