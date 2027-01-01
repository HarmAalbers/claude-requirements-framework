# Backward Compatibility Analysis (round 2, 2027-01-01)

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`, checked against HEAD `eaa59e1` (plugin 7.4.13).

There are no API, data-model or database changes, so no migration is needed. The compatibility surface is the agent
frontmatter (24 tool lists go from ignored to enforced) and the contract between the three team commands and the
Claude Code version that runs them.

## Files Reviewed

- All 25 `plugins/requirements-framework/agents/*.md`: tool lists, and the tools each prompt names
- `plugins/requirements-framework/commands/{arch-review,deep-review,pre-commit,refactor-orchestrate}.md`
- `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md`
- `hooks/test_requirements.py`, `docs/adr/ADR-012`, `CHANGELOG.md`
- The installed plugin copy, 7.4.11

## Resolved since round 1

- `refactor-executor` lists `Read`, and its prompt allows it right before an edit (`refactor-executor.md:6,39`).
- `TaskUpdate` is gone from every agent list and prompt, and no command tells a teammate to close its task.
- The context7 names agree in the agent, the command and the skill.
- ADR-009 names `tools`, and the key test now requires a `tools` key on every agent except `sentry-triage`.

## Checks run

- `hooks/test_requirements.py`: 1736/1741. The 5 failures are the config-validation group known to fail only locally.
  Two earlier runs of the suite in this session were killed (exit 137, cause unknown); the detached run completed.
- The two tests this plan adds: 213/213. `tests/test_partials.py`: 87/87.
- `render_prompts.py --check`: all 62 files fresh. `ruff check .`: clean.

## Findings

### IMPORTANT: The team commands require lead tools that this Claude Code session does not have
- **Location**: `commands/arch-review.md:107,187-191`, `commands/deep-review.md:105,170-174`, `commands/pre-commit.md:198-202`
- **Description**: The plan's "Open" section says the lead has no `TeamCreate`, `TaskCreate`, `TaskUpdate` or `TaskList`.
  I cannot see the lead's tools, so I take that from the plan. The dependency on `TeamCreate` and `TaskList` is older
  than this plan. Step 5 adds one on the lead having `TaskUpdate`, and the new test requires the literal text
  `mark its task complete yourself with TaskUpdate` (`hooks/test_requirements.py:13850-13851`).
- **Impact**: Followed literally, "go on until all review tasks are complete" cannot be met without a task list.
  Only `/pre-commit` has a fallback when `TeamCreate` fails (`pre-commit.md:168`), and it turns a parallel review into
  a sequential one. `/arch-review` and `/deep-review` have none, although the Feature Gate section of ADR-012 asks for
  one; item 8 of the same ADR says there is none since v4.0.0. In practice the lead can improvise, as this round shows.
- **Fix**: Make the report message or report file the completion signal in all three commands, and make the team and
  task-list steps conditional on the tools being there. Change the test in the same commit, or it will block the fix.
  Correct the contradiction in ADR-012 as well.

### IMPORTANT: The context7 rename moves the break to installs with the other plugin
- **Location**: `agents/refactor-investigator.md:6`, `commands/refactor-orchestrate.md:5`, `skills/refactor-orchestration/SKILL.md:12-13`
- **Description**: Still open from round 1, and wider since `51dd08f`. The prefix contains the plugin name. All three
  places now name only `mcp__plugin_context7_context7__*` and no longer `mcp__plugin_context7-plugin_context7__*`.
- **Impact**: With only `context7-plugin` installed, the investigator gets no context7 under its enforced list,
  although its prompt (line 24) requires it. The command and the skill no longer pre-approve the tools there, so they
  may prompt for permission. Installs with the `context7` plugin are fine. Not run on such an install.
- **Fix**: List both prefixes in the three templates and re-render, or document `context7` as the required plugin.

### IMPORTANT: This run is probably not a live check of steps 5 and 6
- **Location**: `.claude/plans/2026-12-31-agent-tools-key.md`, "Testing strategy"
- **Description**: My prompt points to the scripts of the installed plugin 7.4.11. The refactor-advisor reports that its
  prompt still told it to use `TaskUpdate`, a line that 7.4.11 has and the repo no longer has. Steps 5 and 6 are
  7.4.12 and 7.4.13, and both commits are ahead of the local `origin/master`. Which command text the lead ran is unknown to me.
- **Impact**: This run confirms that the lists are enforced (7.4.11), not that the new agent files work. The three
  `refactor-*` agents still have no live dispatch; the plan says they need one and records no result.
- **Fix**: Rerun with `--plugin-dir` on this repo and confirm the version first. Dispatch `refactor-executor`,
  `refactor-investigator` and `refactor-analyzer` once each, and record the results in the plan.

### SUGGESTION: The changelog does not mention that agent tool lists are now enforced
- **Location**: `CHANGELOG.md:8`
- **Description**: Still open from round 1. Auto-updating installs get this behaviour change in a patch release.
- **Fix**: Add a `### Changed` line: agents are limited to their `tools` list, and the lead closes review tasks.

### SUGGESTION: `refactor-advisor` is asked about the git log but has no shell
- **Location**: `agents/refactor-advisor.md:139`
- **Description**: Still open from round 1. Its enforced list has no `Bash`, so it cannot look for `refactor:` commits.
- **Fix**: Drop the git-log example from that question.

## Migration

No data or config migration. Suggested order: (1) completion signal and its test, (2) context7 prefixes, (3) changelog
and the prompt line, (4) live run with the dev build. Steps 1 to 3 are small text edits; I have no basis for
estimating the duration of the live run.

## Summary
- **CRITICAL**: 0
- **IMPORTANT**: 3
- **SUGGESTION**: 2
- **Verdict**: ISSUES FOUND

None of the findings calls for reverting a step.

## Tools available in this run

`Bash`, `Read`, `Write`, `SendMessage`.

- In my `tools` list but not given: `Glob` and `Grep`. I used `grep` through `Bash` instead, so nothing was blocked.
  The four teammates whose round 2 reports I could read (adr-guardian, refactor-advisor, solid-reviewer,
  tdd-validator) have no `Bash` and did get both. My guess is that the two are left out when an agent has `Bash`; in
  round 1 this agent reported having them.
- Told to use but not available: none by my agent instructions or the task. The general session instructions also mention
  `Edit`, `Skill`, `ToolSearch`, `ListAgents` and the `codeanalysis` and `workbench` MCP tools, which I do not have.
- `TaskUpdate` was not given, and nothing in my prompt asks for it.
