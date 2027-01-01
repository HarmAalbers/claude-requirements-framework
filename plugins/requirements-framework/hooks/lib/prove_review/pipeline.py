"""The review: find, merge, prove, judge."""

from __future__ import annotations

import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Callable

from . import proof, workspace
from .claude_cli import ModelError
from .models import Finding, Model, ModelReply, ModelRequest, ReviewResult, Status
from .prompts import LENSES
from .stages import Models, Stages, split_diff


class MeteredModel:
    """Adds up cost and refuses new calls once the budget is spent."""

    def __init__(self, model: Model, max_usd: float | None):
        self._model, self._max_usd = model, max_usd
        self._lock = threading.Lock()
        self.cost_usd = 0.0

    def run(self, request: ModelRequest) -> ModelReply:
        if self._max_usd is not None and self.cost_usd >= self._max_usd:
            raise ModelError(f"budget of ${self._max_usd:.2f} is spent")
        try:
            reply = self._model.run(request)
        except ModelError as e:
            self._add(e.cost_usd)
            raise
        self._add(reply.cost_usd)
        return reply

    def _add(self, cost_usd: float) -> None:
        with self._lock:
            self.cost_usd += cost_usd


def proofs_at_once(cores: int | None) -> int:
    """Each proof may build and test the whole project, so leave the user half the machine."""
    return min(5, max(1, (cores or 1) // 2))


def _log(text: str) -> None:
    print(f"[prove-review] {text}", file=sys.stderr, flush=True)


class ReviewPipeline:
    def __init__(self, model: Model, models: Models = Models(), max_usd: float | None = None,
                 workers: int = 5, test_timeout_s: int = 300, diff_limit: int = 200_000,
                 log: Callable[[str], None] = _log):
        self._meter = MeteredModel(model, max_usd)
        self._stages = Stages(self._meter, models)
        self._workers, self._test_timeout_s = workers, test_timeout_s
        self._diff_limit, self._log = diff_limit, log

    def review(self, target: workspace.Target) -> ReviewResult:
        started = time.monotonic()
        result = ReviewResult(target.base_sha, target.head_sha)
        diff = workspace.read_diff(target)
        if diff.strip():
            candidates = sorted(self._candidates(target, diff, result),
                                key=lambda f: (-f.confidence, -len(f.found_by)))
            self._log(f"{len(candidates)} candidate(s) to check, ${self._meter.cost_usd:.2f} so far")
            with (workspace.CheckoutPool(target.repo, target.head_sha) as checkouts,
                  ThreadPoolExecutor(proofs_at_once(os.cpu_count())) as pool):
                settled = list(pool.map(
                    lambda f: self._settle(f, target, checkouts, result), candidates))
            result.rejected = [f for f in settled if f.status is Status.REJECTED]
            result.unchecked = [f for f in settled if f.status is Status.UNCHECKED]
            order = list(Status)
            result.findings = sorted(
                (f for f in settled if f not in result.rejected + result.unchecked),
                key=lambda f: (order.index(f.status), -f.confidence))
        result.cost_usd = self._meter.cost_usd
        result.seconds = time.monotonic() - started
        return result

    def _candidates(self, target: workspace.Target, diff: str,
                    result: ReviewResult) -> list[Finding]:
        message = workspace.git(target.repo, "log", "--format=%B",
                                f"{target.base_sha}..{target.head_sha}")[:8000]
        jobs = [(lens, part) for part in split_diff(diff, self._diff_limit) for lens in LENSES]
        self._log(f"reading {len(diff)} characters of diff from {len(LENSES)} angles")
        with workspace.checkout(target.repo, target.head_sha) as path:
            def find(job: tuple[str, str]) -> list[Finding] | ModelError:
                try:
                    return self._stages.find(job[0], message, job[1], path)
                except ModelError as e:
                    return e

            with ThreadPoolExecutor(self._workers) as pool:
                answers = list(pool.map(find, jobs))
            failures = [a for a in answers if isinstance(a, ModelError)]
            if len(failures) == len(jobs):
                raise failures[0]
            result.errors += [f"find: {e}" for e in failures]
            found = [f for a in answers if not isinstance(a, ModelError) for f in a]
            try:
                return self._stages.merge(found, path)
            except ModelError as e:
                result.errors.append(f"merge: {e}")
                return found

    def _settle(self, finding: Finding, target: workspace.Target,
                checkouts: workspace.CheckoutPool, result: ReviewResult) -> Finding:
        try:
            with checkouts.lend() as path:
                if finding.kind == "bug":
                    finding = self._prove(finding, target, path, result)
                if finding.status is not Status.REJECTED:
                    finding = self._judge(finding, target, path, result)
        except (workspace.TargetError, OSError) as e:
            result.errors.append(f"{finding.title}: {e}")
            finding = replace(finding, status=Status.UNCHECKED)
        self._log(f"{finding.status.value}: {finding.file}:{finding.line} {finding.title}")
        return finding

    def _prove(self, finding: Finding, target: workspace.Target, path: Path,
               result: ReviewResult) -> Finding:
        """Attach a proof that held when the engine ran it, or the reason there is none."""
        try:
            claim = self._stages.prove(finding, target.base_sha, path)
        except ModelError as e:
            result.errors.append(f"prove {finding.title}: {e}")
            return replace(finding, proof_problem=f"the test author failed: {e}")
        if claim.verdict == "not_a_bug":
            return replace(finding, status=Status.REJECTED, reason=claim.reason)
        if claim.verdict == "cannot_test":
            return replace(finding, proof_problem=f"no test possible here: {claim.reason}")
        attempt = proof.read_attempt(path, claim.test_files, claim.command, claim.setup)
        check = proof.ProofChecker(path, target.head_sha, target.base_sha,
                                   self._test_timeout_s).check(attempt)
        if not check.valid:
            return replace(finding, proof_problem=check.detail)
        return replace(finding, proof=attempt, regression=check.regression,
                       bad_output=check.bad_output)

    def _judge(self, finding: Finding, target: workspace.Target, path: Path,
               result: ReviewResult) -> Finding:
        workspace.reset(path, target.head_sha)
        try:
            real, reason = self._stages.judge(finding, target.base_sha, path)
        except ModelError as e:
            result.errors.append(f"judge {finding.title}: {e}")
            return replace(finding, status=Status.UNCHECKED)
        if not real:
            return replace(finding, status=Status.REJECTED, reason=reason)
        unproven = Status.NOTE if finding.kind == "note" else Status.UNPROVEN
        return replace(finding, status=Status.PROVEN if finding.proof else unproven, reason=reason)
