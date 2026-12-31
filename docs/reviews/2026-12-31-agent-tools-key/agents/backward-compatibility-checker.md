# Backward Compatibility Analysis

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`, checked against its implementation in `d502b3d`, `1385f21` and `59b4753` (already committed).

There are no API, data-model or database changes, so no migration is needed. The compatibility surface is the agent frontmatter: the key is renamed, and 24 lists go from ignored to enforced. The break to look for is an agent losing a tool it relied on.

## Files Reviewed

- All 25 `plugins/requirements-framework/agents/*.md` (tool lists compared with the tools each prompt names) and their `.md.j2`
- `plugins/requirements-framework/commands/{arch-review,deep-review,pre-commit,refactor-orchestrate}.md`
- `plugins/requirements-framework/skills/refactor-orchestration/{SKILL.md,orchestrator-prompt-template.md}`
- `hooks/test_requirements.py`, `tests/test_partials.py`
- `docs/adr/ADR-009`, `ADR-015`, `CHANGELOG.md`
- Local transcripts of earlier runs of these agents (which tools they called)

## Checked and fine

- The rename is complete: no `allowed-tools` key is left in any agent file. Commands and skills correctly keep it.
- No code in `hooks/`, `scripts/` or `tests/` still reads `allowed-tools` from an agent. `tests/test_partials.py:275` reads it from commands, which is correct.
- Every agent that receives a `REPORT FILE` line has `Write`. `commit-planner` has none, and `/arch-review` exempts it.
- Every agent whose prompt runs `prepare-diff-scope` has `Bash`.
- `tool-validator` has no `Edit`. Past runs used `Edit` only on its own report, which `Write` covers.
- Tests: `hooks/test_requirements.py` 1574/1579 (the 5 failures are the known local-only config-validation group), `tests/test_partials.py` 87/87, `render_prompts.py --check` fresh.

## Findings

### IMPORTANT: `TaskUpdate` is listed but was not available in this run
- **Location**: `plugins/requirements-framework/agents/backward-compatibility-checker.md:5`; same entry in the other `/arch-review` lists, added by plan step 1
- **Description**: Step 1 adds `TaskUpdate` so teammates can mark their task complete. This agent's list has `TaskUpdate`, yet the tool was not offered in this run (see "Tools available"). Listing a name does not make the tool exist. The cause was not established; the list itself is not the likely one, since none of the local transcripts of these agents, including those from before the rename, contains a `TaskUpdate` call.
- **Impact**: Teammates cannot mark tasks complete, while `/arch-review` Step 5 waits on the task list. The lead may wait for the timeout although the reports are there. This is not a regression from the rename, but step 1 does not achieve its stated goal in this environment.
- **Fix**: Compare with the "Tools available" sections of the other teammates. If `TaskUpdate` is missing everywhere, let the lead treat the report message or report file as completion. Keeping the name in the lists is harmless.

### IMPORTANT: The context7 tool name depends on which context7 plugin is installed
- **Location**: `plugins/requirements-framework/agents/refactor-investigator.md:6`; old name still at `commands/refactor-orchestrate.md:5` and `skills/refactor-orchestration/SKILL.md:12-13` (and their `.md.j2`)
- **Description**: The plan calls `mcp__plugin_context7_context7__*` the name "as the plugin registers them". Two plugins exist, and both are enabled on this machine: `context7@anthropic-plugin-directory` and `context7-plugin@context7-marketplace`. The prefix contains the plugin name, so the old name matches the second plugin. Local transcripts contain only calls under the new name, so the change is right for this machine.
- **Impact**: With only `context7-plugin` installed, the enforced list now leaves the investigator without context7, although its prompt (line 24) tells it to query context7. Before the rename it inherited the tools under either name. Separately, the command and skill still pre-approve only the old name, so the new-name tools are not covered there and may prompt for permission.
- **Fix**: List both prefixes in `refactor-investigator`, the command and the skill, in the templates, then re-render. A name that does not exist on an install should simply not resolve; confirm that in the dev build.

### IMPORTANT: `refactor-executor` may be unable to edit existing files without `Read`
- **Location**: `plugins/requirements-framework/agents/refactor-executor.md:6`
- **Description**: The plan keeps `Edit`, `Write`, `Bash` because the prompt forbids reading. Claude Code's `Edit` normally refuses a file the agent has not read in its own context. The orchestrator pastes the contents into the prompt, and that may not count as a read. While the list was ignored, the executor could recover with `Read`; now it cannot.
- **Impact**: If the check applies, edits to existing files fail, or the executor falls back to shell edits through `Bash`. **Not verified**: this agent has no `Edit` to try it with, and there are no local executor transcripts. The plan's check, `/arch-review`, never dispatches this agent.
- **Fix**: Dispatch the executor once on an existing file in the dev build. If `Edit` is refused, add `Read` and narrow the prompt rule to "read only the files named in the task, only to enable Edit".

### IMPORTANT: The live check covers only the `/arch-review` agents
- **Location**: `.claude/plans/2026-12-31-agent-tools-key.md:41-42`
- **Description**: The plan says "every agent still has the tools its prompt uses" is checked by running `/arch-review`. That command dispatches at most 8 of the 25 agents, and one of those (`sentry-triage`) has no list.
- **Impact**: At least 17 agents with a newly enforced list go unchecked, including the three `refactor-*` orchestration agents, where the open questions are. `refactor-analyzer` depends on `AskUserQuestion` for its approval step (`refactor-analyzer.md:64-65`); whether a subagent is offered that tool was not checked.
- **Fix**: Add one dispatch each of `refactor-executor`, `refactor-investigator` and `refactor-analyzer`, plus one `/deep-review` run. The prompt-versus-list reading above found no other gap.

### SUGGESTION: Five plan reviewers lose `Bash`, which earlier runs used
- **Location**: line 5 of `adr-guardian.md`, `commit-planner.md`, `refactor-advisor.md`, `solid-reviewer.md`, `tdd-validator.md`
- **Description**: In an earlier review all five used `Bash`, for `grep`, `sed`, `cat`, `ls` and `wc`. `Read`, `Grep` and `Glob` cover that. The one prompt reference that needs a shell is `refactor-advisor.md:139`, which asks about `refactor:` commits in the git log.
- **Fix**: Accept the restriction as intended. Drop the git-log question from `refactor-advisor`, or give it `Bash`.

### SUGGESTION: Record the behaviour change and update ADR-009
- **Location**: `CHANGELOG.md:8`, `docs/adr/ADR-009-agent-auto-fix-plan-validation.md:25,99`
- **Description**: `[Unreleased]` does not mention that agent tool lists are now enforced, although installs with auto-update receive it as a patch. ADR-009 still shows `allowed-tools` as the agent key, with an older list. ADR-015's major-version rule covers removals of public artifacts, so it does not require a major bump here.
- **Fix**: Add a `### Changed` line to the changelog and correct the key in ADR-009.

## Migration

No data or config migration. Order: (1) dispatch the executor and investigator in the dev build, (2) add both context7 prefixes, (3) decide how `/arch-review` detects completion without `TaskUpdate`, (4) changelog and ADR-009. The text edits are a few lines each; the duration of the live runs is not estimated.

## Summary
- **CRITICAL**: 0
- **IMPORTANT**: 4
- **SUGGESTION**: 2
- **Verdict**: ISSUES FOUND

None of the findings calls for reverting the rename.

## Tools available

Tools I can call: `Bash`, `Read`, `Write`, `Glob`, `Grep`, `SendMessage`.

Instructed to use but not available: `TaskUpdate` (to mark task #2 complete). Task #2 is therefore not marked complete by me; the lead needs to do that.

My context says some tools are deferred and may surface later; none did, and I have no `ToolSearch` to look for them.
