# ADR Guardian Review (round 2)

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`, checked against the code with all six steps committed.

No ADR prohibition is violated. Two gaps remain: ADR-012 and the team commands depend on team tools the plan
says the lead no longer has, and one agent prompt still carries the instruction step 5 set out to remove. The
plan was not edited: the first gap needs a decision, and the second is in an agent file, which ADR-009 does not
allow auto-fixing.

## Files Reviewed

- `.claude/plans/2026-12-31-agent-tools-key.md`, and round 1's `RAPPORT.md` and `agents/adr-guardian.md`
- `docs/adr/`: ADR-006, 007, 009, 012, 013, 014 and 015 in full. The other 18 were only searched (status,
  decision and prohibition headings, tool and frontmatter terms), not read.
- `plugins/requirements-framework/agents/`: every tool list; `refactor-executor.md` in full
- `plugins/requirements-framework/commands/arch-review.md` in full; `deep-review` and `pre-commit` searched
- `hooks/test_requirements.py:13804-13862`, `tests/test_partials.py:196-245`

No tests were run and no commits were inspected: this agent has no Bash.

## Relevant ADRs Checked

| ADR | Result |
|---|---|
| ADR-006 plugin architecture | Compliant: one plugin, one version (`plugin.json` is at 7.4.13, as the plan says) |
| ADR-007 deterministic commands | Gap: the wait step names tools the lead may not have, finding 1 |
| ADR-009 agent auto-fix | Compliant; both places now say `tools`. Two small leftovers, finding 3 |
| ADR-012 agent teams | Gap: its model and its failure rule no longer fit, finding 1 |
| ADR-013 output format | Compliant: the review agents the lists cover keep `Write` for their reports |
| ADR-014 refactor orchestration | Compliant on paper: investigator has no `Edit`/`Write`, executor has `Read`. Not run live |
| ADR-015 breaking removals | Not triggered: no command, agent, config value or manifest entry is removed |
| Others | No conflict found in the search |

Resolved since round 1, by reading the files: ADR-009's key, `Read` for the executor, the context7 names in the
command and skill, the required `tools` key in the test, and `TaskUpdate` in the agents' lists.

## Findings

### IMPORTANT: ADR-012 and three commands rely on team tools the lead may not have
- **Location**: `plugins/requirements-framework/commands/arch-review.md.j2:163` (also lines 83, 167 and 233;
  `deep-review.md.j2:81,146,150,228`; `pre-commit.md.j2:122,174,178,258`; `docs/adr/ADR-012-agent-teams-integration.md:58,152`)
- **Description**: The plan's "Open" section reports that the lead in this session has no `TeamCreate`,
  `TaskCreate`, `TaskUpdate` or `TaskList`. I cannot check the lead's tools myself. If it holds, step 5 moved the
  closing of tasks to someone who cannot do it either. ADR-012 also says a command should catch a `TeamCreate`
  failure. `pre-commit` does (line 144); `arch-review` and `deep-review` have no such branch. That missing branch
  predates this plan; the `TaskUpdate` instruction to the lead is new in step 5.
- **Impact**: The lead must improvise at the create, wait and cleanup steps, which is what ADR-007 exists to
  prevent. `pre-commit` would drop to sequential subagents, although teammates and `SendMessage` still work.
- **Fix**: First amend ADR-012, in its own commit, to say how a review team works without `TeamCreate` and a
  shared task list. Recommended: the lead tracks the teammates it spawned and counts a review as done when its
  report message or report file arrives; task tools are used only where they exist. Then change the three
  commands to match. `test_review_lead_closes_the_teammates_tasks` requires the exact sentence "mark its task
  complete yourself with TaskUpdate" (`hooks/test_requirements.py:13851`) and its docstring says the lead "has
  the tool", so the test changes first. This can be a follow-up plan, if this plan says so.

### IMPORTANT: `sentry-triage` is still told to mark its task complete
- **Location**: `plugins/requirements-framework/agents/sentry-triage.md.j2:48`
- **Description**: The "not configured" path says "SendMessage that line to the lead and mark your task complete if
  in teammate mode". Line 111 of the same file says the lead does that. Step 5 corrected line 111
  and missed line 48. The test does not see it, because it searches agent files for the word
  `TaskUpdate` only.
- **Impact**: The prompt contradicts itself and asks for something no teammate can do. Step 5 is incomplete.
- **Fix**: Remove "and mark your task complete" from line 48, render, and bump the version in the same commit. Test
  first: apply the command check's `told_to_close` pattern to the agent bodies too. It matches this line and not
  the correct "The lead marks your task complete".

### SUGGESTION: ADR-009 was changed without an amendment line, and its example is incomplete
- **Location**: `docs/adr/ADR-009-agent-auto-fix-plan-validation.md:5` (example at line 99)
- **Description**: The Status section has no dated entry for the change from `allowed-tools` to `tools`, while
  earlier changes to ADR-006, 007, 009 and 012 each have one. The example says it is `adr-guardian`'s frontmatter
  but lacks `Write` and `SendMessage`, which the agent lists.
- **Fix**: Add an "Amended" line saying that agents use `tools` and that commands and skills use `allowed-tools`,
  and update the example.

### SUGGESTION: A test comment is still out of date
- **Location**: `tests/test_partials.py:220`
- **Description**: The comment says "adr-guardian and friends run as plain subagents without SendMessage". Step 1
  gave them `SendMessage`. Carried over from round 1.
- **Fix**: Say that the partial must fit both a plain subagent and a teammate.

## Next Steps

1. Fix `sentry-triage.md.j2:48`, with the wider test first.
2. Decide how a team works without the task tools and amend ADR-012.
3. Update the three commands and the test that pins the old sentence, here or in a named follow-up plan.

## Summary

- **CRITICAL**: 0
- **IMPORTANT**: 2
- **SUGGESTION**: 2
- **Verdict**: ISSUES FOUND (no ADR prohibition violated, so not BLOCKED; amend ADR-012 before the team
  commands change again)

## Tools available in this run

- `Read`
- `Edit`
- `Write`
- `Glob`
- `Grep`
- `SendMessage`

This equals the `tools` list in `adr-guardian.md`. My instructions name no tool that I lack.
