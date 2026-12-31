# Codex Architecture Review

## Plan Context
`.claude/plans/2026-12-31-agent-tools-key.md`. Intent: rename `allowed-tools` to `tools` in all 24 agents so the tool lists are enforced for the first time, after first correcting the lists that would break (teammate tools, context7 names).

Scope reviewed: `52b3efd..HEAD` (d502b3d, 1385f21, 59b4753). Static review; findings come from Codex, then the cited source was checked with grep and short reads. No tests were run.

## Files Reviewed
- `plugins/requirements-framework/agents/*.md` and `*.md.j2` (24 agents)
- `plugins/requirements-framework/.claude-plugin/plugin.json`
- `hooks/test_requirements.py`
- `tests/test_partials.py`
- Read for context: commands, skills, hooks, `docs/adr/ADR-009-agent-auto-fix-plan-validation.md`

## Findings

### IMPORTANT: Refactor analyzer depends on a tool subagents do not get (pre-existing)
- **Location**: `plugins/requirements-framework/agents/refactor-analyzer.md.j2:6,64-65`; `plugins/requirements-framework/skills/refactor-orchestration/orchestrator-prompt-template.md:276`
- **Description**: The analyzer lists `AskUserQuestion` and needs it for approval of proposed diffs. Codex states, citing the Claude Code subagent docs, that this tool is removed from subagents even when listed. The use in the source is verified; the harness behaviour was not independently checked.
- **Impact**: Phase F cannot complete its approval step when an observation reaches count=3. Not caused by this branch.
- **Fix**: The analyzer returns structured proposals; the orchestrator asks the user and dispatches the approved edits.

### IMPORTANT: Tests permit silently unrestricted agents
- **Location**: `hooks/test_requirements.py:13804-13820`; `tests/test_partials.py:205-216`
- **Description**: The new test only rejects `allowed-tools`; nothing requires `tools`. The report test passes when there is no `tools:` line.
- **Impact**: Deleting `tools`, or misspelling it (`tool:`), passes both tests and restores inheritance of every tool. This is the invariant the branch introduces.
- **Fix**: Require a non-empty `tools` list for every agent except an explicit exception set (`sentry-triage`).

### IMPORTANT: context7 tool names diverge across the refactor workflow
- **Location**: `plugins/requirements-framework/commands/refactor-orchestrate.md.j2:5`; `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md.j2:12-13` (and their renderings)
- **Description**: 1385f21 fixed the investigator to `mcp__plugin_context7_context7__*`; the command and skill still use `mcp__plugin_context7-plugin_context7__*`.
- **Impact**: On commands and skills this key grants pre-approval, so the tools are not removed, but the real tools are not pre-approved: unexpected permission prompts, possibly interrupting unattended runs. Outside the plan's stated scope.
- **Fix**: Update both templates, re-render, and add a consistency test over the context7 names.

### SUGGESTION: Teammate capabilities are duplicated without a contract test
- **Location**: `plugins/requirements-framework/agents/adr-guardian.md.j2:5`; `plugins/requirements-framework/commands/arch-review.md.j2:105-157`; `tests/test_partials.py:205-223`
- **Description**: Codex reports 13 agents repeating one identical seven-tool list and 4 repeating another. Tests check `Write` only, not `SendMessage`, `TaskUpdate` or the `Bash` needed by `diff_scope_load.j2`.
- **Impact**: The mismatch fixed by d502b3d can return without CI noticing.
- **Fix**: Assert required tool subsets per role, keeping the `commit-planner` reporting exception.

### SUGGESTION: ADR-009 still prescribes the ignored key
- **Location**: `docs/adr/ADR-009-agent-auto-fix-plan-validation.md:25,99`
- **Description**: The ADR describes agent permissions with `allowed-tools` and gives a copyable frontmatter example.
- **Impact**: A new agent copied from it gets every tool.
- **Fix**: Amend to `tools`.

### Note from this run (not from Codex, not counted)
`codex-arch-reviewer.md:25` lists `TaskUpdate`, and this agent was spawned with `SendMessage` but without `TaskUpdate`. So listing a tool does not guarantee it is available (possibly the task tools are off in this session; cause not checked). The plan's step 1 adds `TaskUpdate` to the teammates on the assumption it will be there; check this in the live `/arch-review` run.

## Other checks (Codex)
- No script, hook or render partial reads `allowed-tools` from agent files; `tests/test_partials.py:275` targets commands, which is correct.
- `refactor-executor` without `Read` matches its dispatch protocol.
- All 24 template and rendered tool lists match.
- `/arch-review`, `/deep-review` and `/pre-commit` teammates list the tools their dispatch prompts require.

## Summary
- **CRITICAL**: 0
- **IMPORTANT**: 3
- **SUGGESTION**: 2
- **Verdict**: ISSUES FOUND

## Tools available
`Bash`, `Read`, `Write`, `Glob`, `Grep`, `SendMessage`

Told to use but not available: `TaskUpdate` (task #7 could not be marked complete).
