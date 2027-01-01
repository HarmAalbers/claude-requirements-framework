"""The review: find, merge, prove, judge."""

from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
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
        reply = self._model.run(request)
        with self._lock:
            self.cost_usd += reply.cost_usd
        return reply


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
            candidates = self._candidates(target, diff, result)
            self._log(f"{len(candidates)} candidate(s) to check, ${self._meter.cost_usd:.2f} so far")
            with ThreadPoolExecutor(self._workers) as pool:
                settled = list(pool.map(lambda f: self._settle(f, target, result), candidates))
            result.rejected = [f for f in settled if f.status is Status.REJECTED]
            order = list(Status)
            result.findings = sorted(
                (f for f in settled if f.status is not Status.REJECTED),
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
                result: ReviewResult) -> Finding:
        try:
            with workspace.checkout(target.repo, target.head_sha) as path:
                if finding.kind == "note":
                    return self._judge(finding, proof.ProofCheck(False), target, path)
                return self._prove(finding, target, path, result)
        except (ModelError, workspace.TargetError, OSError) as e:
            result.errors.append(f"{finding.title}: {e}")
            return replace(finding, status=Status.UNPROVEN, reason="could not be checked")

    def _prove(self, finding: Finding, target: workspace.Target, path, result) -> Finding:
        try:
            claim = self._stages.prove(finding, target.base_sha, path)
        except ModelError as e:
            result.errors.append(f"prove {finding.title}: {e}")
            return self._judge(finding, proof.ProofCheck(False), target, path)
        if claim.verdict == "not_a_bug":
            return replace(finding, status=Status.REJECTED, reason=claim.reason)
        attempt = proof.read_attempt(path, claim.test_files, claim.command)
        checker = proof.ProofChecker(path, target.head_sha, target.base_sha, self._test_timeout_s)
        check = checker.check(attempt)
        proven = replace(finding, proof=attempt, regression=check.regression) if check.valid else finding
        return self._judge(proven, check, target, path)

    def _judge(self, finding: Finding, check: proof.ProofCheck, target: workspace.Target,
               path) -> Finding:
        workspace.reset(path, target.head_sha)
        judged, real = self._stages.judge(finding, finding.proof, check.bad_output,
                                          check.regression, target.base_sha, path)
        if not real:
            status = Status.REJECTED
        elif finding.kind == "note":
            status = Status.NOTE
        else:
            status = Status.PROVEN if check.valid else Status.UNPROVEN
        self._log(f"{status.value}: {finding.file}:{finding.line} {finding.title}")
        return replace(judged, status=status)
