# TDD review: agent tool lists under `tools`

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`

The three steps are already committed (d502b3d, 1385f21, 59b4753), so the plan was compared with the
code as it stands. No tests were run (no Bash tool); statements about tests come from reading them.

**Verdict**: APPROVED, with two IMPORTANT gaps to close.

## Checks

| Question | Answer |
|---|---|
| Test strategy present? | Yes, `## Testing strategy` |
| TDD sequence? | Yes for step 3 (red before, green after); none for steps 1 and 2 |
| Tests per component? | Step 3 yes; steps 1 and 2 have no automated test |
| Breaking change covered? | Partly: the key is tested, the tool lists that are now enforced are not |
| Tests wired in? | Yes: the new test is registered in `main()` (`hooks/test_requirements.py:14103`); CI runs that suite and `tests/test_*.py` |

## Findings

### IMPORTANT 1: steps 1 and 2 have no regression test

The rename makes the lists matter, so a wrong list is the breaking change. The plan leaves that to a
manual `/arch-review` run. Part of it is static and can be tested:

- **Step 1**: every agent that `arch-review`, `deep-review` or `pre-commit` spawns as a teammate, if it
  has a `tools` line, lists `SendMessage` and `TaskUpdate`. If someone drops one, no current test fails.
- **Step 2**: no agent list contains the old prefix `mcp__plugin_context7-plugin_context7__`.
  This pins only the spelling, not whether the plugin registers that name.

The manual run also cannot cover step 2: `/arch-review` does not spawn `refactor-investigator`.

Suggested addition to the plan's testing strategy:

```markdown
- `test_review_teammates_may_report_and_close_their_task`: each agent spawned as a teammate by
  arch-review, deep-review or pre-commit lists `SendMessage` and `TaskUpdate`, or has no `tools` key.
  Red before step 1.
- `test_agents_name_context7_tools_as_registered`: no agent lists
  `mcp__plugin_context7-plugin_context7__*`. Red before step 2.
- Live check: also spawn `refactor-investigator` once and let it list its tools.
```

Since the steps are committed, show red by temporarily reverting one list.

### IMPORTANT 2: the key test passes when an agent has no list at all

`test_agents_declare_tools_under_the_key_claude_code_reads` (`hooks/test_requirements.py:13804`) only
asserts that `allowed-tools` is absent. Delete the `tools:` line, or misspell it as `tool:`, and it stays
green while the agent inherits every tool, which is the plan's original problem.
`test_review_agents_may_write_their_report` (`tests/test_partials.py:205`) also accepts a missing line.

Fix: also assert that `tools` is present, with `sentry-triage` as the one named exception.

### SUGGESTION 1: old context7 names remain outside the agents

`commands/refactor-orchestrate.md(.j2):5` and `skills/refactor-orchestration/SKILL.md(.j2):12-13` still
use `mcp__plugin_context7-plugin_context7__*`. The plan keeps the `allowed-tools` key there but does not
mention the names. Fix them, or record them under "Left as it is"; if fixed, widen the step 2 test to
commands and skills.

### SUGGESTION 2: stale comment and count

- `tests/test_partials.py:220` says "adr-guardian and friends run as plain subagents without
  SendMessage"; step 1 gave them `SendMessage`.
- The plan says "the 24 agents" and "all 24 agents"; the directory has 25. 24 have a list, and
  `sentry-triage` has none.

### Live observation: a listed tool can still be missing

`agents/tdd-validator.md:5` lists `TaskUpdate`, but this run did not have it, so task #3 could not be
marked complete. The cause is not established here. A static test cannot catch this, so the live check
should compare each teammate's actual tools with its list, and the lead should not wait on task status
from a teammate without `TaskUpdate`.

## Plan edits

None. The REPORT FILE instruction limits writing to this file, so the proposed text is above.

## Summary

- CRITICAL: 0
- IMPORTANT: 2
- SUGGESTION: 2
- Verdict: APPROVED

## Tools available

Callable: `Read`, `Edit`, `Write`, `Glob`, `Grep`, `SendMessage`.

Told to use but not available: `TaskUpdate`.
