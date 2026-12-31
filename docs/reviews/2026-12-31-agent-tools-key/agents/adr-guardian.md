# ADR Guardian Review

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`

The plan breaks no ADR prohibition. Three gaps should be closed: ADR-009 still documents the old key, and two
agents' lists may not work once enforced. The plan was not edited (no auto-fix): each fix adds scope or needs a choice.

The plan's three steps are already committed (d502b3d, 1385f21, 59b4753), so this review ran after
implementation, not as a gate before it.

## Files Reviewed

- `.claude/plans/2026-12-31-agent-tools-key.md`
- `docs/adr/`: ADR-006, 007, 009, 012, 013, 014, 015 and 021 read in full. The other 17 were only searched
  (headings, prohibitions, tool and frontmatter terms).
- `plugins/requirements-framework/agents/`: the tool lists of all agents; `refactor-executor.md` in full
- `plugins/requirements-framework/commands/arch-review.md`
- `hooks/test_requirements.py` and `tests/test_partials.py` (the tests the plan names)

No tests were run: this agent has no Bash.

## Relevant ADRs Checked

| ADR | Result |
|---|---|
| ADR-006 plugin architecture | Compliant: one plugin, one version, bumped per step |
| ADR-007 deterministic commands | Compliant: no command workflow changes |
| ADR-009 agent auto-fix | Intent kept (`adr-guardian` has `Edit`); its text is now wrong, see finding 1 |
| ADR-012 agent teams | Direction compliant (teammates get `SendMessage`); `TaskUpdate` did not arrive, see finding 2 |
| ADR-013 output format | Compliant: review agents keep `Write` for their reports |
| ADR-014 refactor orchestration | Investigator loses `Write`/`Edit`, as intended; executor at risk, see finding 3 |
| ADR-015 breaking removals | Not triggered: no public artifact is removed |
| ADR-021 uv | Compliant: no new Python entrypoint |
| Others | No conflict found in the search |

## Findings

### IMPORTANT: ADR-009 still prescribes `allowed-tools` for an agent
- **Location**: `docs/adr/ADR-009-agent-auto-fix-plan-validation.md:25` (also line 99)
- **Description**: The Decision says `adr-guardian` has `Edit` "in its `allowed-tools`", and the configuration
  example shows `allowed-tools: ["Read", "Edit", "Glob", "Grep"]`. The plan replaces that key and does not mention
  the ADR.
- **Impact**: The approved ADR documents the key that Claude Code ignores on agents. Following it brings the bug
  back, and the new test then contradicts the ADR.
- **Fix**: Add a step that amends ADR-009: a dated Status line, `tools` in both places, the current list in the
  example, and one sentence that agents use `tools` while commands and skills use `allowed-tools`. Commit it
  separately from code. No new ADR is needed.

### IMPORTANT: `TaskUpdate` is listed for `adr-guardian` but was not available in this run
- **Location**: `plugins/requirements-framework/agents/adr-guardian.md:5`
- **Description**: Step 1 adds `SendMessage` and `TaskUpdate` to the teammates. In this run `SendMessage` was
  available and `TaskUpdate` was not. The absence of Bash suggests the list is enforced. The cause is not
  established. One possibility: `TaskUpdate` is a deferred tool, and this agent has no `ToolSearch` to load it.
- **Impact**: The agent cannot mark its task complete. `/arch-review` Step 5 waits for the task list, so it can
  run into its timeout for every affected teammate.
- **Fix**: Compare the "Tools available" sections of the other teammates, find the cause, then either make the
  tool reachable or let the lead mark tasks complete when a report arrives. Record the outcome in the plan.

### IMPORTANT: `refactor-executor` may be unable to edit existing files once its list is enforced
- **Location**: `plugins/requirements-framework/agents/refactor-executor.md:6`
- **Description**: The plan keeps `Edit`, `Write`, `Bash` without `Read` because the prompt forbids reading. The
  tool descriptions in this session say `Edit` fails unless the file was read with `Read` first, and `Write` fails
  when overwriting an unread file. Until now the executor inherited `Read`. This is inferred from the tool
  descriptions; the executor was not run.
- **Impact**: ADR-014's executor could fail on chunks that change existing files, or fall back to editing through
  Bash. The plan's only live check, `/arch-review`, does not run this agent.
- **Fix**: Before release, run the executor once on an existing file with the dev build. If it fails, add `Read`
  and narrow the prompt rule to "read only the files you are about to edit".

### SUGGESTION: The old context7 tool names remain in the command and the skill
- **Location**: `plugins/requirements-framework/commands/refactor-orchestrate.md.j2:5`
- **Description**: Step 2 corrects the names only in `refactor-investigator`. This command and
  `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md.j2:12-13` still use
  `mcp__plugin_context7-plugin_context7__*`. The key is right there; the names are not.
- **Fix**: Correct both templates, re-render and bump the version, or list them under "Left as it is" with a reason.

### SUGGESTION: The new test passes when an agent has no tool list at all
- **Location**: `hooks/test_requirements.py:13818`
- **Description**: The test only checks that `allowed-tools` is absent. Deleting a `tools` line passes, and that
  agent then inherits every tool again.
- **Fix**: Also require a `tools` key, with `sentry-triage` as the one named exception.

### SUGGESTION: Two statements are out of date
- **Location**: `tests/test_partials.py:220`
- **Description**: The comment says `adr-guardian` runs "without SendMessage", which step 1 changed. The plan
  (line 5) says "the 24 agents" in the directory; there are 25, of which 24 have a list.
- **Fix**: Update the comment and write "24 of the 25 agents".

## Next Steps

1. Amend ADR-009 in its own commit.
2. Find out why `TaskUpdate` is missing.
3. Run `refactor-executor` once on an existing file.

## Summary

- **CRITICAL**: 0
- **IMPORTANT**: 3
- **SUGGESTION**: 3
- **Verdict**: ISSUES FOUND (no ADR prohibition violated, so not BLOCKED)

## Tools available

- `Read`
- `Edit`
- `Write`
- `Glob`
- `Grep`
- `SendMessage`

Instructed to use but not available: `TaskUpdate`. Task #1 is therefore not marked complete; the lead has to do that.
