## SOLID Review Summary

**Verdict**: APPROVED
**Plan size**: Large by file count (24 agents x 2 files, two test files, `plugin.json`), but a mechanical
frontmatter rename with no new classes, modules or inheritance
**Principles checked**: SRP, OCP, LSP, ISP, DIP (applied proportionally)

### Findings

| Principle | Status | Details |
|-----------|--------|---------|
| SRP | OK | One concern per step; the lists are corrected before the rename enforces them. |
| OCP | OK | No stable Python code is modified; only test code changes. |
| LSP | N/A | No inheritance. |
| ISP | Warning | By analogy (a tool list is the agent's interface): enforcing it makes gaps matter. See findings 1 and 2. |
| DIP | Warning | By analogy: external context7 tool names are hard-coded in several files, and only one is corrected. See finding 3. |

No egregious violation, so nothing blocks. The findings are mostly about completeness of the tool
contract, not about class design.

### IMPORTANT: 1. `refactor-executor` has `Edit` without `Read`, which may break once enforced

`plugins/requirements-framework/agents/refactor-executor.md:6` lists `["Edit", "Write", "Bash"]`, and the
plan keeps it because the prompt forbids reading. But the `Edit` tool description in this session says the
file must be Read in the conversation first "or the call will fail", and `Write` says the same for
overwriting an existing file. Inlined contents in the prompt are not a Read call. Until now the agent
inherited `Read`; the rename removes it.

Not verified at runtime: I did not dispatch the agent. Before merging, run it once on an existing file. If
the edit is refused, add `Read` and narrow the prompt rule to "read only the files you are about to edit".
The planned `/arch-review` run does not exercise this agent.

### IMPORTANT: 2. `TaskUpdate` is listed for this agent but was not available in this run

Step 1 adds `SendMessage` and `TaskUpdate`. `solid-reviewer.md:5` lists both, yet this session offered
`SendMessage` and not `TaskUpdate`, so I could not mark task #4 complete. The cause is not established (it
may be how the agent was launched, or that the tool is not offered to it). The plan's claim that the
teammates "gain" the tool therefore does not hold for this run. Compare the tool lists reported by the
other reviewers, then either fix the cause or let the command not depend on teammates updating tasks.

### IMPORTANT: 3. The context7 name correction covers one of three places

Step 2 corrects the name in `refactor-investigator` only. The old
`mcp__plugin_context7-plugin_context7__*` names remain in:

- `plugins/requirements-framework/commands/refactor-orchestrate.md:5` (and `.md.j2`)
- `plugins/requirements-framework/skills/refactor-orchestration/SKILL.md:12-13` (and `.md.j2`)

"Commands and skills keep `allowed-tools`" is right about the key, but does not address these stale
values. This is Shotgun Surgery: one external name, several sites. Correct them in the same step, or list
them under "Left as it is" with a reason.

### SUGGESTION: 4. The new test checks only that the wrong key is absent

`test_agents_declare_tools_under_the_key_claude_code_reads` (`hooks/test_requirements.py:13804`) passes for
an agent with no list at all, which is the unrestricted state the plan sets out to end.
`test_review_agents_may_write_their_report` also accepts a missing line. Assert that `tools` is present,
with `sentry-triage` as the one named exception.

### SUGGESTION: 5. "Read-only" for `refactor-investigator` stays partly a prompt rule

Its list still has `Bash`, which can write files. The rename removes `Edit` and `Write`, a real
improvement, but the plan should not imply that the list alone makes the agent read-only.

### Auto-Fixes Applied

None. The plan has no SOLID Considerations section, but the REPORT FILE instruction permits writing only
this report. Suggested text, to go after "Testing strategy":

```markdown
## SOLID Considerations

| Principle | Status | Notes |
|-----------|--------|-------|
| SRP | OK | One concern per step |
| OCP | N/A | No production Python changes |
| LSP | N/A | No inheritance |
| ISP | Note | Each agent's `tools` list holds what its prompt uses, no more |
| DIP | Note | External MCP tool names are corrected everywhere they occur |
```

### Recommendations

- Settle findings 1 to 3 before merging; none needs a redesign.
- No Protocols, ABCs or injection are warranted for this change.

## Summary

- CRITICAL: 0
- IMPORTANT: 3
- SUGGESTION: 2
- Verdict: APPROVED

Based on reading the plan, the agent files and the tests. No tests or agents were run.

## Tools available

- Read
- Edit
- Write
- Glob
- Grep
- SendMessage

Instructed to use but not available: `TaskUpdate` (task #4 was not marked complete).
