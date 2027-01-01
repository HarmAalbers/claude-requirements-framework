"""Show a review result, as Markdown for people and JSON for scoring."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict
from pathlib import Path

from .models import Finding, ProofAttempt, ReviewResult, Status
from .workspace import encode

_SECTIONS = (
    (Status.PROVEN, "Proven bugs", "Each has a test that fails on this code and passes with the fix."),
    (Status.UNPROVEN, "Likely bugs, not proven", "Judged real, but without a valid proof."),
    (Status.NOTE, "Notes", "Problems no test can show."),
)


def to_json(result: ReviewResult) -> str:
    return json.dumps(asdict(result), indent=2)


def _proof_dir(number: int) -> str:
    return f"proofs/{number}"


def _commands(proof: ProofAttempt) -> str:
    return "\n".join(filter(None, (proof.setup, proof.command)))


def _render(number: int, finding: Finding) -> str:
    lines = [f"### {number}. {finding.title}", f"`{finding.file}:{finding.line}`", "", finding.body]
    if finding.status is Status.UNPROVEN and finding.reason:
        lines += ["", f"Why it is listed: {finding.reason}"]
        if finding.proof_problem:
            lines += ["", f"Why there is no proof: {finding.proof_problem}"]
    if finding.proof:
        when = " It passed before this change." if finding.regression else ""
        lines += ["", f"Test and fix: `{_proof_dir(number)}/`.{when}", "",
                  f"```bash\n{_commands(finding.proof)}\n```", "",
                  f"```diff\n{finding.proof.fix_patch.rstrip()}\n```"]
    return "\n".join(lines)


def to_markdown(result: ReviewResult) -> str:
    counts = ", ".join(f"{sum(f.status is s for f in result.findings)} {s.value}"
                       for s, _, _ in _SECTIONS)
    parts = ["# Prove Review", f"`{result.base_sha[:10]}..{result.head_sha[:10]}`: {counts}"]
    if result.incomplete:
        parts.append("**This review is incomplete.** Some steps failed (see the end), so bugs may "
                     "be missing.")
    numbered = list(enumerate(result.findings, 1))
    for status, title, explanation in _SECTIONS:
        chosen = [_render(n, f) for n, f in numbered if f.status is status]
        if chosen:
            parts += [f"## {title}", explanation, *chosen]
    if not result.findings:
        parts.append("No bugs confirmed." if result.incomplete else "No bugs found.")
    for title, findings in (("Not checked, so possibly wrong", result.unchecked),
                            ("Checked and rejected", result.rejected)):
        if findings:
            parts += [f"## {title}",
                      "\n".join(f"- `{f.file}:{f.line}` {f.title}" for f in findings)]
    if result.errors:
        parts += ["## Problems during the review", "\n".join(f"- {e}" for e in result.errors)]
    parts.append(f"Cost ${result.cost_usd:.2f} at list price, {result.seconds / 60:.1f} minutes.")
    return "\n\n".join(parts) + "\n"


def write(result: ReviewResult, out_dir: Path) -> None:
    """Save the report, with each proof as files the user can copy into the project."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "RAPPORT.md").write_text(to_markdown(result), errors="replace")
    (out_dir / "result.json").write_text(to_json(result))
    shutil.rmtree(out_dir / "proofs", ignore_errors=True)  # a re-review reuses the folder
    for number, finding in enumerate(result.findings, 1):
        if finding.proof:
            folder = out_dir / _proof_dir(number)
            for name, content in {**finding.proof.test_files,
                                  "fix.patch": finding.proof.fix_patch}.items():
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(encode(content))
