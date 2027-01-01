"""Check a proof by running it. The author's word that a test fails counts for nothing."""

from __future__ import annotations

import os
import re
import signal
import subprocess
from pathlib import Path
from typing import Mapping

from . import workspace
from .models import ProofAttempt, ProofCheck

_SECRET = re.compile(r"TOKEN|SECRET|KEY|PASSW|CREDENTIAL|AUTH", re.IGNORECASE)
_TIMED_OUT = -1


def test_environment(env: Mapping[str, str]) -> dict[str, str]:
    """The environment for reviewed code: everything except what looks like a secret."""
    return {k: v for k, v in env.items() if not _SECRET.search(k)}


def _is_inside(root: Path, relative: str) -> bool:
    return (root / relative).resolve().is_relative_to(root.resolve())


def read_attempt(path: Path, test_files: list[str], command: str) -> ProofAttempt:
    """Collect what a proof author left in its checkout: tests, and the rest as the fix."""
    tests = {}
    for name in test_files:
        source = path / name
        if _is_inside(path, name) and source.is_file():
            tests[os.path.relpath(source, path)] = source.read_text(errors="replace")
    fix = workspace.git(path, "diff", "--no-color", "--no-ext-diff", "--binary", "HEAD", "--", ".",
                        *(f":(exclude,literal){name}" for name in tests))
    return ProofAttempt(tests, command, fix)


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
            return ProofCheck(False, detail=str(e)[:300])

    def _run_all(self, attempt: ProofAttempt) -> ProofCheck:
        bad, output = self._run(attempt, self._head)
        if bad in (0, _TIMED_OUT):
            outcome = "passes" if bad == 0 else "hangs"
            return ProofCheck(False, detail=f"the test {outcome} on the reviewed code")
        fixed, fixed_output = self._run(attempt, self._head, attempt.fix_patch)
        if fixed != 0:
            return ProofCheck(False, detail=f"the test fails on the fix: {fixed_output[-300:]}")
        again, _ = self._run(attempt, self._head)
        if again == 0:
            return ProofCheck(False, detail="the test is flaky")
        old, _ = self._run(attempt, self._base)
        return ProofCheck(True, regression=old == 0, bad_output=output)

    def _run(self, attempt: ProofAttempt, sha: str, patch: str = "") -> tuple[int, str]:
        workspace.reset(self._path, sha)
        for name, content in attempt.test_files.items():
            target = self._path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        if patch:
            subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=self._path,
                           input=patch, text=True, check=False, capture_output=True)
        return self._execute(attempt.command)

    def _execute(self, command: str) -> tuple[int, str]:
        process = subprocess.Popen(
            ["bash", "-c", command], cwd=self._path, env=test_environment(os.environ),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", start_new_session=True,
        )
        try:
            output, _ = process.communicate(timeout=self._timeout_s)
            return process.returncode, output[-4000:]
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            return _TIMED_OUT, "timed out"
