"""The model-backed steps of a review. Each builds a request and reads its answer."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import merging, prompts
from .models import Finding, Model, ModelRequest

READ_ONLY = ("Read", "Grep", "Glob")
READ_AND_GIT = (*READ_ONLY, "Bash")
FULL = (*READ_AND_GIT, "Edit", "Write")


@dataclass(frozen=True)
class Models:
    """Which model serves which step."""
    find: str = "opus"
    merge: str = "sonnet"
    prove: str = "opus"
    judge: str = "opus"


@dataclass(frozen=True)
class ProofClaim:
    verdict: str
    reason: str
    test_files: list[str]
    command: str
    setup: str


def split_diff(diff: str, limit: int) -> list[str]:
    """Cut a diff between files into parts of at most `limit` characters where possible."""
    parts: list[str] = []
    for section in re.split(r"(?m)^(?=diff --git )", diff):
        if parts and len(parts[-1]) + len(section) <= limit:
            parts[-1] += section
        elif section:
            parts.append(section)
    return parts


def repo_relative(file: str, checkout: Path) -> str:
    """Reviewers sometimes name a file by its place in the checkout, which is deleted afterwards."""
    return file.removeprefix(f"{checkout}/")


class Stages:
    def __init__(self, model: Model, models: Models):
        self._model, self._models = model, models

    def find(self, lens: str, message: str, diff: str, path: Path) -> list[Finding]:
        reply = self._model.run(ModelRequest(
            label=f"find:{lens}", prompt=prompts.find(lens, message, diff),
            system=prompts.FIND_SYSTEM, schema=prompts.FIND_SCHEMA, cwd=str(path),
            model=self._models.find, tools=READ_ONLY))
        return [Finding(found_by=(lens,), **{
                    **{k: item[k] for k in prompts.FINDING_FIELDS},
                    "file": repo_relative(item["file"], path)})
                for item in reply.data["findings"]]

    def merge(self, findings: list[Finding], path: Path) -> list[Finding]:
        if len(findings) < 2:
            return findings
        reply = self._model.run(ModelRequest(
            label="merge", prompt=prompts.merge(findings), system=prompts.MERGE_SYSTEM,
            schema=prompts.MERGE_SCHEMA, cwd=str(path), model=self._models.merge))
        return merging.apply_groups(findings, reply.data["groups"])

    def prove(self, finding: Finding, base_sha: str, path: Path) -> ProofClaim:
        data = self._model.run(ModelRequest(
            label=f"prove:{finding.title}", prompt=prompts.prove(finding, base_sha),
            system=prompts.PROVE_SYSTEM, schema=prompts.PROVE_SCHEMA, cwd=str(path),
            model=self._models.prove, tools=FULL, timeout_s=1800)).data
        return ProofClaim(data["verdict"], data["reason"], data["test_files"],
                          data["test_command"], data["setup_command"])

    def judge(self, finding: Finding, base_sha: str, path: Path) -> tuple[bool, str]:
        data = self._model.run(ModelRequest(
            label=f"judge:{finding.title}", prompt=prompts.judge(finding, base_sha),
            system=prompts.JUDGE_SYSTEM, schema=prompts.JUDGE_SCHEMA, cwd=str(path),
            model=self._models.judge, tools=READ_AND_GIT)).data
        return data["real"], data["reason"]
