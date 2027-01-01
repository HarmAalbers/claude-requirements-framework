"""The data that moves between the review stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class Status(str, Enum):
    CANDIDATE = "candidate"
    PROVEN = "proven"        # a test fails on the reviewed code and passes on the fix
    UNPROVEN = "unproven"    # judged real, but without a valid test
    NOTE = "note"            # nothing a test could show, e.g. a wrong comment
    REJECTED = "rejected"
    UNCHECKED = "unchecked"  # the review stopped before anyone judged it


@dataclass(frozen=True)
class ProofAttempt:
    test_files: dict[str, str]
    command: str
    fix_patch: str
    setup: str = ""   # installs what the test needs, for someone starting from a clean checkout


@dataclass(frozen=True)
class ProofCheck:
    valid: bool
    regression: bool = False
    detail: str = ""
    bad_output: str = ""


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    title: str
    body: str
    kind: str
    confidence: float
    found_by: tuple[str, ...] = ()
    status: Status = Status.CANDIDATE
    reason: str = ""
    proof: ProofAttempt | None = None
    regression: bool = False
    bad_output: str = ""      # what the test printed on the reviewed code
    proof_problem: str = ""   # why the test that was tried proves nothing


@dataclass
class ReviewResult:
    base_sha: str
    head_sha: str
    findings: list[Finding] = field(default_factory=list)
    rejected: list[Finding] = field(default_factory=list)
    unchecked: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cost_usd: float = 0.0
    seconds: float = 0.0

    @property
    def incomplete(self) -> bool:
        """Some step failed, such as at a usage limit, so bugs may be missing."""
        return bool(self.errors)


@dataclass(frozen=True)
class ModelRequest:
    label: str
    prompt: str
    system: str
    schema: dict[str, Any]
    cwd: str
    model: str
    tools: tuple[str, ...] = ()
    timeout_s: int = 900


@dataclass(frozen=True)
class ModelReply:
    data: dict[str, Any]
    cost_usd: float


class Model(Protocol):
    def run(self, request: ModelRequest) -> ModelReply: ...
