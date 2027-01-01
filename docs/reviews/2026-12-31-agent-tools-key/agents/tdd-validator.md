# TDD review, round 2: agent tool lists under `tools`

Plan: `.claude/plans/2026-12-31-agent-tools-key.md`. Reviewed 2027-01-01 against the working tree, with all six
steps committed. This replaces the round 1 report, which is in commit `eaa59e1`.

No tests were run (no Bash tool). Statements about tests come from reading them.

**Verdict**: APPROVED, with three IMPORTANT gaps.

## TDD Review Summary

| Question | Answer |
|---|---|
| Test strategy present? | Yes, `## Testing strategy` |
| TDD sequence? | Yes, "red, then green". Not applied to steps 1 to 3, which have no test |
| Tests per component? | Steps 4 and 6 yes; step 5 yes with a hole (IMPORTANT 1); steps 1 to 3 none |
| Breaking change (lists now enforced) covered? | Partly: key and absence of `TaskUpdate` are tested, required tools are not |
| Tests wired in? | Yes, `hooks/test_requirements.py:14145-14146`; CI runs that suite, `tests/test_*.py` and `render_prompts.py --check` |

Resolved since round 1: the key test now requires `tools` on every agent except `sentry-triage`
(`hooks/test_requirements.py:13825`), and the context7 names agree in the agent, command and skill.

## Findings

### IMPORTANT 1: one agent still tells the teammate to close its task, and the step 5 test misses it

`agents/sentry-triage.md:48` and `agents/sentry-triage.md.j2:48` still say "SendMessage that line to the lead and
mark your task complete if in teammate mode". Line 111 of the same file says the lead does that, so the prompt
contradicts itself, and step 5 is not finished.

Cause: `test_review_lead_closes_the_teammates_tasks` applies its `told_to_close` pattern only to the three
commands. For agents it only looks for the word `TaskUpdate` (`hooks/test_requirements.py:13857`), which this
sentence does not contain.

Fix, test first: also assert `not told_to_close.search(body)` in the agent loop. By reading, it goes red on exactly
the two sentry-triage files; the other agents say "The lead marks your task complete", which the pattern does
not match. Then drop the clause from line 48 of the template and render.

### IMPORTANT 2: steps 1 to 3 still have no regression test (open from round 1)

No test fails when:

- a teammate's list loses `SendMessage` (step 1);
- the old `mcp__plugin_context7-plugin_context7__` prefix returns in an agent, command or skill (step 2);
- `refactor-executor` loses `Read` (step 3).

These are static facts, and under enforcement each loss removes a tool the agent's work needs. The plan's "Not
covered" paragraph does not name them. Proposed text for the testing strategy:

```markdown
- `test_agents_list_the_tools_their_role_needs`: every agent the three team commands spawn lists
  `SendMessage`, or is `sentry-triage`; every agent that lists `Edit` also lists `Read`.
- `test_context7_tools_are_named_as_registered`: no agent, command or skill contains
  `mcp__plugin_context7-plugin_context7__`.
```

The current lists satisfy both, so show red by temporarily undoing one list. The second test pins the spelling only,
not that the plugin registers the name.

### IMPORTANT 3: the open point has no test plan, and the current test pins the text it questions

The plan's `## Open` says the lead has no `TeamCreate`, `TaskCreate`, `TaskUpdate` or `TaskList` in this session.
The step 5 test requires the literal sentence "mark its task complete yourself with TaskUpdate" in all three
commands (`hooks/test_requirements.py:13851`), and its docstring says the lead "has the tool". Any fix
of the open point therefore starts by changing this test.

The plan should say which behaviour is wanted, then the test follows. For example: the wait step counts a review as
done when the teammate's report message arrives, and uses the task list only when the lead has those tools.

I did not check the lead's tools myself; this rests on the plan's statement.

### SUGGESTION 1: list the `refactor-*` live dispatch under `## Open`

The plan says the three `refactor-*` agents "need their own dispatch" but records no result. Steps 2 and 3 concern
two of them, so their effect is unverified. Put it under `## Open` with what to observe: the executor edits an
existing file, the investigator lists the context7 tools, the analyzer does or does not get `AskUserQuestion`.

### SUGGESTION 2: stale comment (open from round 1)

`tests/test_partials.py:220` says "adr-guardian and friends run as plain subagents without SendMessage"; step 1 gave
them `SendMessage`.

## Auto-fixes applied

None. The REPORT FILE instruction limits writing to this file, so the proposed text is above.

## Summary

- CRITICAL: 0
- IMPORTANT: 3
- SUGGESTION: 2
- Verdict: APPROVED. The plan has a strategy, test types and a test-first sequence, which is what this check
  requires. It does not say that every breaking change is tested: IMPORTANT 2 is the remaining gap for the lead's
  synthesis rule on untested breaking changes.

## Tools available in this run

Given: `Read`, `Edit`, `Write`, `SendMessage`, `Glob`, `Grep`. This equals the `tools` list in
`agents/tdd-validator.md:5`.

Told to use but not available: none by the agent's own instructions or the task prompt. The general session
instructions also mention `Skill`, `ToolSearch`, `ListAgents`, Bash and some MCP tools (`codeanalysis`, `workbench`),
none of which I have. There is no `TaskUpdate`, and nothing in the agent prompt asks for it any more.
