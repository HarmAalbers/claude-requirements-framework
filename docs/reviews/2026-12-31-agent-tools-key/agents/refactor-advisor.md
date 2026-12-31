# Refactor Advisor Analysis

## Plan Analyzed
- `.claude/plans/2026-12-31-agent-tools-key.md`: rename the agents' `allowed-tools` key to `tools`, after
  correcting the lists that would break once enforced.
- The change is already committed: 59b4753 is HEAD and the working tree has `tools` in 24 agents. The findings
  are therefore follow-up commits on this branch, not true prep commits.

The rename itself needs no structural preparation: it is mechanical, and correcting the lists first was the right
order. The friction is in what the newly enforced lists expose.

## Files Examined
- `plugins/requirements-framework/agents/*.md` and `*.md.j2` (tool lists of all; `refactor-executor` in full)
- `plugins/requirements-framework/commands/arch-review.md.j2` (dispatches the changed teammates)
- `plugins/requirements-framework/commands/refactor-orchestrate.md.j2` (tool list)
- `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md.j2` (frontmatter)
- `hooks/test_requirements.py`, `tests/test_partials.py`, `tests/test_frontmatter.py`, `.github/workflows/ci.yml`

This was a read-only analysis: no tests were run and no other agent was dispatched.

## Findings

### IMPORTANT: `refactor-executor` loses `Read`, which Edit depends on
- **Location**: `plugins/requirements-framework/agents/refactor-executor.md.j2:6` (also lines 19 and 39)
- **Pattern**: Harden Before Depending
- **Description**: The list is `["Edit", "Write", "Bash"]`. The Edit tool's description, as given to this agent,
  says: "You must Read the file in this conversation before editing, or the call will fail." Write says that
  overwriting an existing file that was not Read will fail. While the key was ignored, the executor inherited `Read`.
  The plan keeps the list because the prompt forbids reading, but the prompt cannot lift the tool's precondition.
- **Impact**: Chunks that change existing files, the executor's main job, would fail or be pushed to edits through
  Bash. Inferred from the tool descriptions, not observed in a run.
- **Fix**: Dispatch the executor from the dev build on a one-line edit of an existing file. If it fails, add `Read`
  and narrow the two prompt rules to "read only the files named in the task". Render, and bump `plugin.json`.

### IMPORTANT: `TaskUpdate` is listed but did not reach this agent
- **Location**: `plugins/requirements-framework/agents/refactor-advisor.md.j2:37`; the other four teammates of plan step 1
  have the same entry
- **Pattern**: none; a gap in the plan's outcome, not a refactoring
- **Description**: The list names seven tools and this run received six: `TaskUpdate` is missing. `SendMessage` did
  arrive. The cause is not established. One candidate: it is a deferred tool that needs `ToolSearch` to load, and
  `ToolSearch` is not in the list.
- **Impact**: This agent could not mark task #5 complete. `/arch-review` Step 5 waits on the task list, so a lead
  that relies on it would wait until the timeout.
- **Fix**: Compare the "Tools available" sections of the other teammates. If all lack `TaskUpdate`, find the cause
  (for example by adding `ToolSearch` to one agent and rerunning) before changing the lists. Otherwise, let the
  command treat the report message as completion.

### SUGGESTION: Use one frontmatter reader for the prompt tests
- **Location**: `hooks/test_requirements.py:13804-13820`, `tests/test_partials.py:205-216`, `tests/test_frontmatter.py:68-105`
- **Pattern**: Normalize Before Expanding
- **Description**: Frontmatter is read in three ways: YAML parsing, a hand split, and a line-prefix scan. The new
  guard only checks that `allowed-tools` is absent, so a misspelled or dropped `tools` key passes. The `Write` check
  also passes when it finds no line, so it would have stopped checking silently had the plan not updated it.
- **Fix**: Move the guard to `tests/test_frontmatter.py`, on its existing YAML parsing and file scan, and require a
  non-empty `tools` list on every agent except `sentry-triage`. CI already runs that file. The project's rule to add tests to
  `hooks/test_requirements.py` first argues for the current place; the stricter assertion is worth adding either way.

### SUGGESTION: Correct the context7 names in the command and skill too
- **Location**: `plugins/requirements-framework/commands/refactor-orchestrate.md.j2:5`,
  `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md.j2:12-13`
- **Pattern**: Normalize Before Expanding
- **Description**: Plan step 2 corrects `mcp__plugin_context7-plugin_context7__*` in `refactor-investigator` only. The
  command and skill of the same workflow still use the old names, and their context7 validation is "non-optional".
  The key is right there; the names are not.
- **Fix**: Replace the names in both templates, render, and bump `plugin.json`.

## Minor plan correction
- There are 25 agents, not 24: 24 have a list and `sentry-triage` has none.

## Plan section not added
The Edit that adds `## Preparatory Refactoring` to the plan was denied by the permission system, so the plan is
unchanged. No other route was tried. Proposed text, to insert after "Testing strategy":

```markdown
## Preparatory Refactoring

> The rename is already committed (59b4753), so these land as separate follow-up commits.

### Refactoring 1: `refactor-executor` can edit existing files under an enforced list
- **Pattern**: Harden Before Depending
- **Current state**: the list has no `Read`, while Edit's description requires a Read before editing
- **Target state**: `Read` is listed; the prompt allows reading only the files named in the task
- **Files**: `agents/refactor-executor.md.j2` and its rendering, `plugin.json`
- **Effort**: Small (< 30 min)
- **Risk**: Medium (no unit test covers it)
- **Verification**: dispatch it from the dev build on a one-line edit of an existing file, before and after

### Refactoring 2: one frontmatter reader for the prompt tests
- **Pattern**: Normalize Before Expanding
- **Current state**: three ways of reading frontmatter; the new guard only checks that the old key is absent
- **Target state**: the guard uses the YAML parsing in `tests/test_frontmatter.py` and requires a non-empty
  `tools` list on every agent except `sentry-triage`
- **Files**: `tests/test_frontmatter.py`, `hooks/test_requirements.py`
- **Effort**: Small (< 30 min)
- **Risk**: Low (test code only)
- **Verification**: put `allowed-tools` back on one agent, see the guard go red, then run both suites

### Refactoring 3: the context7 tool names agree everywhere
- **Pattern**: Normalize Before Expanding
- **Current state**: `commands/refactor-orchestrate` and `skills/refactor-orchestration/SKILL` keep the old names
- **Target state**: all use `mcp__plugin_context7_context7__*`
- **Files**: those two `.md.j2` files and their renderings, `plugin.json`
- **Effort**: Small (< 30 min)
- **Risk**: Low
- **Verification**: a grep for `context7-plugin` under `plugins/` finds nothing; `render_prompts.py --check` passes

### Skip Conditions
- Skip Refactoring 1 only if a live run shows the executor editing an existing file without `Read`.
- Refactorings 2 and 3 can follow later; neither blocks the rename.
```

## Summary
- **CRITICAL**: 0
- **IMPORTANT**: 2
- **SUGGESTION**: 2
- **Verdict**: REFACTORING RECOMMENDED

## Tools available
- `Read`
- `Edit`
- `Write`
- `Glob`
- `Grep`
- `SendMessage`

Told to use but not available: `TaskUpdate`. Task #5 is therefore not marked complete.
