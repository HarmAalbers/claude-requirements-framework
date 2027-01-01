# Codex Architecture Review (round 2)

## Plan Context
`.claude/plans/2026-12-31-agent-tools-key.md`: rename the agents' `allowed-tools` key to `tools`, so the lists are enforced, after correcting the lists that would break. Steps 5 and 6 move task closing to the lead. The "Open" section says the lead may lack the task tools too.

Scope: `d502b3d~1..eaa59e1`, `docs/reviews` excluded, plus the working-tree plan (with its uncommitted "Open", "Commit Plan" and "Preparatory Refactoring" sections). Codex ran read-only and ran no tests.

**Run history.** The first two Codex runs, started from a foreground shell command, were killed (exit 137; the second log ends in "turn interrupted"). The cause is not established. The third, as a background task, finished with exit 0. The findings below are from that run.

**What was checked afterwards.** I confirmed findings 2, 3, 5, the `AskUserQuestion` use in 4 and the tool lists by reading the source. The harness behaviour in findings 1 and 4 (which Codex supports with the Claude Code docs) was not checked here.

## Files Reviewed
- `plugins/requirements-framework/agents/*.md.j2` and renderings
- `plugins/requirements-framework/commands/{arch-review,deep-review,pre-commit}.md.j2`
- `plugins/requirements-framework/skills/refactor-orchestration/`
- `hooks/test_requirements.py`, `tests/test_partials.py`

Paths below are relative to `plugins/requirements-framework/` unless they start with `hooks/` or `tests/`.

## Findings

### CRITICAL: Review orchestration depends on lead tools that may not exist
- **Location**: `commands/arch-review.md.j2:83,163-169,233`, `commands/deep-review.md.j2:81,146-152,228`, `commands/pre-commit.md.j2:122,174-180,258`
- **Description**: All three commands need team creation, a shared task list and lead-side `TaskUpdate`. The plan's "Open" section records a session where the lead had none. `allowed-tools` grants permission; it cannot provide a missing tool. `/pre-commit` handles a failed `TeamCreate`, but not an implicit team without tasks.
- **Impact**: The workflow cannot run as written and may stall waiting, although teammates delivered their reports.
- **Fix**: Track completion by received reports, explicit skips and timeouts. Make task bookkeeping and team creation/deletion conditional, each on its own.
- **Note (mine)**: this is the plan's known open point. Codex rates it CRITICAL; since reports still arrive through `SendMessage`, IMPORTANT is also defensible.

### IMPORTANT: Sentry skip path still tells the teammate to close its task
- **Location**: `agents/sentry-triage.md.j2:48` (and its rendering); `hooks/test_requirements.py:13841-13861`
- **Description**: Line 48 says "mark your task complete if in teammate mode", which contradicts line 111 ("The lead marks your task complete"). The test checks that phrasing in commands only; in agent bodies it looks just for `TaskUpdate`.
- **Impact**: The skip path asks for an operation no subagent can do. Step 5 missed it.
- **Fix**: Drop the clause, and apply the `told_to_close` regex to agent bodies too (allowing "The lead marks ...").

### IMPORTANT: Executor dispatch contradicts the executor's new Read rule
- **Location**: `agents/refactor-executor.md.j2:6,39`; `skills/refactor-orchestration/orchestrator-prompt-template.md:165`
- **Description**: `ec2906b` added `Read`, and the agent says to Read each file right before editing it. The dispatch template it is actually launched with still says "DO NOT read any files or grep the codebase".
- **Impact**: Contradictory instructions; an obedient executor has its `Edit` refused.
- **Fix**: In the template, forbid exploratory reads only and permit reading the edit targets.

### IMPORTANT: Analyzer depends on an unavailable interactive tool (carried over)
- **Location**: `agents/refactor-analyzer.md.j2:6,64-68`; `skills/refactor-orchestration/orchestrator-prompt-template.md:274-285`
- **Description**: The analyzer owns user approval through `AskUserQuestion`, which per the Claude Code subagent docs (as cited by Codex) is filtered from subagents even when listed.
- **Impact**: The retrospective cannot complete its promotion and approval step.
- **Fix**: Return proposed diffs; the orchestrator asks the user and dispatches the approved edits.

### IMPORTANT: Report-file rule conflicts with the plan edits `/arch-review` asks for (carried over in part)
- **Location**: `commands/arch-review.md.j2` (Step 4, refactor-advisor prompt); `hooks/lib/llm/prompts/partials/review_report_file.j2`; `agents/refactor-advisor.md.j2:146-148,274`
- **Description**: The advisor is told to Edit the plan, gets a `REPORT FILE` line, and the included partial then says "Write only that file: never edit code or any other file". Round 1 saw plan edits denied; the instruction conflict itself is a separate cause to fix.
- **Impact**: A required plan section can go missing.
- **Fix**: In team reviews the lead is the only plan writer; teammates return proposed sections in their reports. Keep the standalone auto-fix behaviour separate.

### SUGGESTION: One source for the review wait rule
- **Location**: the wait step of the three commands; `hooks/test_requirements.py:13850-13852`
- **Description**: Three templates duplicate the completion policy, and the test pins its exact wording, including the assumption that the lead has `TaskUpdate`.
- **Fix**: The shared partial the plan proposes (`review_team_wait.j2`), with per-command timeouts; test the rendered behaviour.

### SUGGESTION: Protect role-specific tool contracts (carried over)
- **Location**: `hooks/test_requirements.py:13817-13826`; `tests/test_partials.py:205-216`; `agents/refactor-investigator.md.j2:6`
- **Description**: A missing or misspelled `tools` key now fails (round 1 resolved), but an empty list passes. `SendMessage` is not asserted. The context7 names agree today but are maintained in three places and depend on the installation.
- **Fix**: Assert non-empty lists, required tools per role and equal context7 names across the workflow.

## Resolved since round 1
`TaskUpdate` is out of every agent list; `refactor-executor` has `Read`; the context7 names agree; ADR-009 names `tools`; the key test requires `tools`.

## Summary
- **CRITICAL**: 1
- **IMPORTANT**: 4
- **SUGGESTION**: 2
- **Verdict**: ISSUES FOUND

## Tools available in this run
`Bash`, `Read`, `Write`, `SendMessage`

- Listed in the agent's `tools` on this branch but not given here: `Glob`, `Grep`.
- Told to use but not available: `TaskUpdate`. The instructions this agent ran with still say "Mark your task complete via TaskUpdate", a line the branch's template no longer has, so this run apparently used an older agent definition than HEAD. It is therefore not a live check of the branch's version of this agent.
