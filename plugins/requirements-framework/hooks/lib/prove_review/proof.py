"""Check a proof by running it. The author's word that a test fails counts for nothing."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from . import processes, workspace
from .models import ProofAttempt, ProofCheck


def _is_inside(root: Path, relative: str) -> bool:
    return (root / relative).resolve().is_relative_to(root.resolve())


def _output(done: processes.Completed) -> str:
    return f"{done.stdout[-2000:]}\n{done.stderr[-2000:]}".strip()


def read_attempt(path: Path, test_files: list[str], command: str,
                 setup: str = "") -> ProofAttempt:
    """Collect what a proof author left in its checkout: tests, and the rest as the fix."""
    tests = {}
    for name in test_files:
        source = path / name
        if _is_inside(path, name) and source.is_file():
            tests[os.path.relpath(source, path)] = workspace.decode(source.read_bytes())
    workspace.git(path, "add", "--all", "--intent-to-add")  # so that new files show in the diff
    fix = workspace.git(path, "diff", "--no-color", "--no-ext-diff", "--binary", "HEAD", "--", ".",
                        *(f":(exclude,literal){name}" for name in tests))
    return ProofAttempt(tests, command, fix, setup)


class ProofChecker:
    """Runs a test on the reviewed code, on the fixed code, and on the old code."""

    def __init__(self, path: Path, head_sha: str, base_sha: str, timeout_s: int = 300):
        self._path, self._head, self._base = path, head_sha, base_sha
        self._timeout_s = timeout_s

    def check(self, attempt: ProofAttempt) -> ProofCheck:
        if not (attempt.test_files and attempt.command and attempt.fix_patch.strip()):
            return ProofCheck(False, detail="test, command or fix is missing")
        if not all(_is_inside(self._path, name) for name in attempt.test_files):
            return ProofCheck(False, detail="a test file lies outside the checkout")
        try:
            return self._run_all(attempt)
        except (workspace.TargetError, OSError) as e:
            return ProofCheck(False, detail=f"the proof could not be run: {e}"[:300])

    def _run_all(self, attempt: ProofAttempt) -> ProofCheck:
        bad = self._run(attempt, self._head)
        if bad.timed_out or bad.returncode == 0:
            outcome = "hangs" if bad.timed_out else "passes"
            return ProofCheck(False, detail=f"the test {outcome} on the reviewed code")
        fixed = self._run(attempt, self._head, attempt.fix_patch)
        if fixed.returncode != 0:
            return ProofCheck(False, detail=f"the test fails on the fix: {_output(fixed)[-300:]}")
        if self._run(attempt, self._head).returncode == 0:
            return ProofCheck(False, detail="the test is flaky")
        old = self._run(attempt, self._base)
        return ProofCheck(True, regression=old.returncode == 0, bad_output=_output(bad))

    def _run(self, attempt: ProofAttempt, sha: str, patch: str = "") -> processes.Completed:
        workspace.reset(self._path, sha)
        if patch:
            workspace.git(self._path, "apply", "--whitespace=nowarn", "-", stdin=patch)
        for name, content in attempt.test_files.items():
            target = self._path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(workspace.encode(content))
        with tempfile.TemporaryDirectory() as cache:
            # A fresh bytecode cache per run: a stale one could hide the fix or the bug.
            env = {**processes.user_environment(os.environ, self._path), "PYTHONPYCACHEPREFIX": cache}
            return processes.run(["bash", "-c", attempt.command], self._path, env, self._timeout_s)
