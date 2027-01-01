# Refactor Advisor Analysis (round 2, 2027-01-01)

## Plan Analyzed
- `.claude/plans/2026-12-31-agent-tools-key.md`: the agents' tool lists move from `allowed-tools` to `tools`, after
  correcting the lists that enforcement would break.
- All six steps are committed (last: `4addf3a`, 7.4.13), so they need no preparation any more. What can still be
  prepared is the change the plan's "Open" section asks for: the three team commands name lead tools that the lead
  may not have.

Resolved since round 1: `refactor-executor` has `Read`, the context7 names agree in agent, command and skill, the
key test requires a `tools` key, and `TaskUpdate` left the agents' lists.

This was a read-only analysis: no tests were run.

## Files Examined
- `plugins/requirements-framework/commands/{arch-review,deep-review,pre-commit}.md.j2`
- `plugins/requirements-framework/agents/*.md.j2` (tool lists and task instructions; `refactor-executor` in full)
- `hooks/lib/llm/prompts/partials/review_output_dir.j2`
- `hooks/test_requirements.py:13804-13862`, `tests/test_partials.py`, `tests/test_frontmatter.py`, `.github/workflows/ci.yml`
- `docs/adr/ADR-012-agent-teams-integration.md:1-70`

## Findings

### IMPORTANT: `sentry-triage` still tells the agent to mark its task complete
- **Location**: `plugins/requirements-framework/agents/sentry-triage.md.j2:48` (and the rendered `.md:48`);
  test gap at `hooks/test_requirements.py:13855-13862`
- **Pattern**: none; an incomplete step 5, not a refactoring
- **Description**: The "not configured" skip path says "SendMessage that line to the lead and mark your task complete
  if in teammate mode". Line 111 of the same file says the lead does that. It is the only agent with the instruction
  left. The test misses it because it searches agent files for the word `TaskUpdate` only; the `told_to_close` regex,
  which matches this sentence, is applied only to the commands.
- **Impact**: On that path the agent is told to do something it has no tool for, and its two instructions contradict
  each other. Step 5's claim that the agent prompts drop the instruction does not hold.
- **Fix**: Apply `told_to_close` to the agent bodies as well (red on `sentry-triage`), then drop "and mark your task
  complete" from line 48, render, and bump `plugin.json`.

### IMPORTANT: Give the wait step one source before fixing "Open"
- **Location**: `commands/arch-review.md.j2:161-169`, `commands/deep-review.md.j2:144-156`, `commands/pre-commit.md.j2:172-184`
- **Pattern**: Normalize Before Expanding
- **Description**: The same wait rule is written out in three commands. Step 5 had to edit the same two sentences in
  each. The fix for "Open" (the lead may have no `TaskUpdate` or `TaskList`) would edit them again.
- **Impact**: One decision, three templates and three renderings: Shotgun Surgery. The copies can drift apart.
- **Fix**: Move the shared text to `hooks/lib/llm/prompts/partials/review_team_wait.j2` and include it in the three
  commands, as `review_output_dir.j2` already is. Keep each command's timeouts in the command. Leave the create and
  cleanup steps where they are: their task lists and fallbacks differ. The wait test reads both `.md.j2` and `.md`;
  its `.md.j2` half must then check the include instead of the sentence.

### SUGGESTION: Settle the missing-`TeamCreate` path in the same fix
- **Location**: `commands/arch-review.md.j2:81-101`, `commands/deep-review.md.j2:79-102`, `commands/pre-commit.md.j2:144`;
  `docs/adr/ADR-012-agent-teams-integration.md:58`
- **Pattern**: Normalize Before Expanding
- **Description**: ADR-012 says a team command falls back gracefully when `TeamCreate` fails. Only `/pre-commit` has such a
  path, and it goes to sequential subagents. In this session named agents and `SendMessage` were available while, per
  the plan, the lead has no `TeamCreate`, so that fallback would give up messaging that is there.
- **Fix**: When "Open" is fixed, state one rule for all three commands: without `TeamCreate` or the task tools, spawn
  the named agents anyway and count a review as done when its report message arrives.

### SUGGESTION: One frontmatter reader for the prompt tests (still open from round 1)
- **Location**: `hooks/test_requirements.py:13819-13827`, `tests/test_partials.py:209-216` and `274-281`, `tests/test_frontmatter.py:68-91`
- **Pattern**: Normalize Before Expanding
- **Description**: Frontmatter is still read in three ways. The key test now requires a `tools` key, but not a value, so
  an empty `tools:` line passes. What Claude Code does with an empty list was not checked.
- **Fix**: Let `tests/test_frontmatter.py` own the key check on its existing YAML parsing, and require a non-empty list. CI
  runs that file. Worth doing only when these tests are next changed.

## Plan section
The Edit on the plan was accepted this time: `## Preparatory Refactoring` is now at the end of the plan, after
"Testing strategy". It holds one refactoring, the shared wait step, and is not repeated here.

## Summary
- **CRITICAL**: 0
- **IMPORTANT**: 2
- **SUGGESTION**: 2
- **Verdict**: REFACTORING RECOMMENDED

## Tools available in this run
- `Read`
- `Edit`
- `Write`
- `Glob`
- `Grep`
- `SendMessage`

Told to use but not available: `TaskUpdate`. My instructions contain "Mark your task complete via TaskUpdate when done".

That line is no longer in the repo's `agents/refactor-advisor.md`. It is in the installed plugin copy, version 7.4.11
(`~/.claude/plugins/cache/requirements-framework/requirements-framework/7.4.11/agents/refactor-advisor.md:256`), whose
`tools` list also still names `TaskUpdate`. So this agent most likely ran from the installed 7.4.11 and not from the
dev build. In that case this run is no live check of steps 5 and 6 for this agent; the lead should confirm which build
was loaded.
