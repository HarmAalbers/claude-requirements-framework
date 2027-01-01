## SOLID Review Summary

Round 2 (2027-01-01), plan against the code at `eaa59e1`, all six steps committed.

**Verdict**: APPROVED
**Plan size**: Large by file count (24 agents and 3 commands, each as template and rendering, plus tests), but
prompt and frontmatter edits only: no new Python classes, modules or inheritance
**Principles checked**: SRP, OCP, LSP, ISP, DIP (by analogy: a tool list is the agent's interface)

### Round 1 findings

| Round 1 finding | Now |
|---|---|
| `refactor-executor` has `Edit` without `Read` | Resolved: `Read` is listed, and the prompt (line 39) limits it to files about to be edited. Not dispatched by me |
| `TaskUpdate` listed but not delivered | Resolved in the lists (step 6); one prompt leftover, see finding 1 |
| context7 name corrected in one of three places | Resolved: agent, command and skill agree |
| Test passes without a `tools` key | Resolved: the key is required except on `sentry-triage` |
| `refactor-investigator` "read-only" is partly a prompt rule (`Bash`) | Unchanged, accepted; not counted again |

### Findings

| Principle | Status | Details |
|-----------|--------|---------|
| SRP | OK | One concern per step. Closing tasks now has one owner, the lead |
| OCP | OK | No production Python changes |
| LSP | N/A | No inheritance |
| ISP | Warning | One agent prompt still asks for an action its interface does not offer (finding 1) |
| DIP | Warning | Three commands depend directly on harness task tools that a session may lack (finding 2) |

### IMPORTANT: 1. `sentry-triage` still tells the teammate to mark its task complete

- **Location**: `plugins/requirements-framework/agents/sentry-triage.md.j2:48` and `sentry-triage.md:48`
- **Description**: The skip path says "SendMessage that line to the lead and mark your task complete if in
  teammate mode". Line 111 of the same file says the lead does it. Step 5 corrected one of the two sites, so
  the plan's claim that the prompts drop the instruction is not fully true.
- **Why the test misses it**: `test_review_lead_closes_the_teammates_tasks` applies the `told_to_close`
  regex only to the three commands. For agents it searches for the literal `TaskUpdate`, which line 48 does
  not contain.
- **Impact**: The "Sentry not configured" path asks for something a subagent cannot do. Low runtime damage,
  but it is exactly the defect step 5 set out to remove.
- **Fix**: Delete "and mark your task complete" on line 48. Apply the existing `told_to_close` regex to the
  agent bodies too: it matches line 48, and not the correct sentence "The lead marks your task complete",
  because it needs `mark` followed by a space.

### IMPORTANT: 2. The commands' completion rule depends on task tools the lead may not have

- **Location**: `commands/arch-review.md.j2:83-101,163-167`, `commands/deep-review.md.j2:81-102,146-150`,
  `commands/pre-commit.md.j2:122-144,174-178`
- **Description**: The plan's "Open" section already records that the lead in this session has no
  `TeamCreate`, `TaskCreate`, `TaskUpdate` or `TaskList`; I did not verify that myself. The design cause is
  that "the review is finished" is defined as task-list state. What the commands really need is each
  teammate's report message or its report file, and both exist without a task list.
- **Shotgun Surgery**: the rule is the same two sentences copied into three templates, and the test pins the
  exact wording `mark its task complete yourself with TaskUpdate`. Settling the open point therefore touches
  three templates, three renderings and the test. Only `pre-commit` has a fallback when `TeamCreate` fails.
- **Impact**: Without those tools, `arch-review` and `deep-review` have no written path for Step 3/4 and the
  wait step; the lead must improvise.
- **Fix**: Put the wait rule in one partial under `hooks/lib/llm/prompts/partials/`, included by all three.
  State completion as "the report message arrived or the teammate finished", and make the task list optional
  bookkeeping for when the tools exist. Let the test check the include instead of the sentence. Make this a
  plan step, not only an open note.

### SUGGESTION: 3. Two test comments state what is no longer true

- `hooks/test_requirements.py:13836` says the lead "has the tool"; the plan's Open section contradicts that.
- `tests/test_partials.py:220` says "adr-guardian and friends run as plain subagents without SendMessage"
  (raised in round 1, still there).

Correct the first together with finding 2.

### SUGGESTION: 4. `refactor-advisor` asks about the git log without a tool to read it

`agents/refactor-advisor.md.j2:139` asks whether there are `refactor:` commits in the git log, but its list has
no `Bash` (raised in round 1, still there). Drop the question, or let the lead pass recent commit subjects in
the prompt. Adding `Bash` for one question would widen the interface more than it is worth.

### Auto-Fixes Applied

None: the REPORT FILE instruction allows writing only this report. The plan has no SOLID section. Suggested
text, to go after "Testing strategy":

```markdown
## SOLID Considerations

| Principle | Status | Notes |
|-----------|--------|-------|
| SRP | OK | One concern per step; the lead alone closes tasks |
| OCP | N/A | No production Python changes |
| LSP | N/A | No inheritance |
| ISP | Note | Each agent's `tools` list and its prompt name the same tools |
| DIP | Note | Commands wait on report messages and files; the harness task list is optional |
```

### Recommendations

- Fix finding 1 now: one line in the template, its rendering, a test extension and a version bump.
- Settle finding 2 as one step covering all three commands.
- No Protocols, ABCs or injection are warranted for this change.

## Summary

- CRITICAL: 0
- IMPORTANT: 2
- SUGGESTION: 2
- Verdict: APPROVED (no egregious SOLID violation; the warnings need no redesign)

Based on reading the plan, the templates, the renderings and the tests. I ran no tests and dispatched no agents.

## Tools available in this run

- Read
- Edit
- Write
- Glob
- Grep
- SendMessage

This equals the `tools` list in `solid-reviewer.md:5`. My instructions name no tool that I lack.
