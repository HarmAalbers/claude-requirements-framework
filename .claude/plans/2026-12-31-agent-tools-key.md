# Agent tool lists under `tools`

## Problem

The 25 agents in `plugins/requirements-framework/agents/` declared their tool list under
`allowed-tools` (24 of them; `sentry-triage` has no list). That is the frontmatter key of commands
and skills. Claude Code ignores it on an agent (debug log: "did you mean tools?"), and an agent
without `tools` inherits every tool. So no list was ever enforced: `refactor-investigator`,
read-only by its prompt, was registered with all tools.

## Change

Rename `allowed-tools` to `tools` in every agent template (`*.md.j2`) and its rendering (`*.md`).
The rename enforces the lists for the first time, so the lists that would break under enforcement
are corrected first, while the key is still ignored.

All steps are committed. Each bumps `plugins/requirements-framework/.claude-plugin/plugin.json`.

| Step | Commit | Version | What |
|---|---|---|---|
| 1 | `d502b3d` | 7.4.8 | `/arch-review` teammates (`adr-guardian`, `tdd-validator`, `solid-reviewer`, `refactor-advisor`, `commit-planner`) gain `SendMessage` (and `TaskUpdate`, taken out again in step 6) |
| 2 | `51dd08f` | 7.4.9 | The context7 tools are named as the plugin registers them (`mcp__plugin_context7_context7__*`), in `refactor-investigator`, the `refactor-orchestrate` command and the `refactor-orchestration` skill |
| 3 | `ec2906b` | 7.4.10 | `refactor-executor` gains `Read`: `Edit` refuses a file that was not read |
| 4 | `9b379f9` | 7.4.11 | The rename itself, in all 24 agents with a list; ADR-009 names `tools`; the test requires a `tools` key on every agent except `sentry-triage` |
| A | `9b18426` | none | ADR-012 amended (2027-01-01): a review team works without `TeamCreate` and a task list; the report is the completion signal |
| P | `f41820b` | 7.4.12 | The wait step of `/arch-review`, `/deep-review` and `/pre-commit` comes from `partials/review_team_wait.j2` |
| 5 | `6624597` | 7.4.13 | The lead tracks teammates by their report: no command tells a teammate to mark its task complete; the lead waits on reports and closes a task only where a task list exists |
| 6 | `27a2094` | 7.4.14 | `TaskUpdate` leaves the `tools` list of 19 agents |
| 7 | `dfbc2ac` | 7.4.15 | The create step says what to do without `TeamCreate` (`partials/review_team_without_tools.j2`); cleanup deletes a team only if one was created |

### Why steps 5 and 6

The first `/arch-review` of this plan (2026-12-31, `docs/reviews/2026-12-31-agent-tools-key/RAPPORT.md`)
was its live check. `SendMessage` reached all seven teammates; `TaskUpdate` reached none, although
each listed it. No subagent gets `TaskUpdate`, so the teammate cannot close its own task and the
lead does it.

## Left as it is

- `sentry-triage` keeps no list: it needs the Sentry MCP tools, whose names differ per install.
- Commands and skills keep `allowed-tools`, the right key there.
- The `git_hash` frontmatter key (an unknown-key warning per file) is written by
  `update-plugin-versions.sh` and the CI auto-bump; a separate decision.
- `refactor-analyzer` lists `AskUserQuestion`, which a subagent may not get (pre-existing, not verified).

## Decided (2027-01-01): option A

Harm chose option A for the lead without `TeamCreate`, `TaskCreate`, `TaskUpdate`, `TaskList` and
`TeamDelete`: completion by report, the wait rule in one partial, team and task tools used only
where they exist, ADR-012 amended, all in this branch (steps A, P, 5, 6, 7 above).

Deciding sources: ADR-007 (a command's steps are executed as written, so a step naming a tool the
lead lacks cannot stay); ADR-012:58 and note 8 (a `TeamCreate` failure is handled gracefully; its
contradiction on the fallback is resolved by the amendment); the repo's fail-open principle; the
refactoring guideline and refactor-advisor (the partial first, then the change).

`/pre-commit`: a missing `TeamCreate` takes the implicit team, as the other two commands do; its
subagent fallback stays for a `TeamCreate` call that exists and fails, and for a single review agent.

Still to do before the gate can open: a re-review (`/arch-review`), which needs a session started
with `--plugin-dir` on this repo to exercise the new text.

## Open

- Steps 1 to 3 have no regression test: nothing fails when a teammate's list loses `SendMessage`,
  `refactor-executor` loses `Read`, or the old context7 prefix returns.
- The context7 prefix carries the plugin's name. An install with `context7-plugin` instead of
  `context7` gets no context7 tools in `refactor-investigator` since step 2.
- `skills/refactor-orchestration/orchestrator-prompt-template.md:165` still tells the executor
  "DO NOT read any files", against step 3's `Read` before `Edit`.
- `partials/review_report_file.j2` says "Write only that file", while `/arch-review` asks
  `refactor-advisor` and `commit-planner` to Edit the plan.
- No run with the dev build yet: both reviews ran the installed plugin (7.4.10, then 7.4.11), so
  steps 5 and 6 and the three `refactor-*` agents have no live check.

## Testing strategy

Test first (red, then green), in `hooks/test_requirements.py`, registered in `main()`:

- `test_agents_declare_tools_under_the_key_claude_code_reads`: for every `agents/*.md` and
  `agents/*.md.j2`, the frontmatter has no `allowed-tools` key, and has a `tools` key unless the
  agent is `sentry-triage`.
- `test_review_lead_closes_the_teammates_tasks`: the three team commands (`.md.j2` and `.md`) tell
  no teammate to mark its task complete and do tell the lead to; no agent file mentions
  `TaskUpdate`, in its prompt or in its `tools` list.
- `tests/test_partials.py::test_review_agents_may_write_their_report` reads the `tools:` line,
  so it keeps checking that review agents may `Write` their report.

Not covered by a unit test: that Claude Code enforces the lists and that every agent still has the
tools its prompt uses. That is checked by running `/arch-review` with the dev build; the three
`refactor-*` agents are not dispatched by it and need their own dispatch.

---

## Commit Plan

Refs read on 2027-01-01: `master` = `origin/master` = `1e5f719`. Steps 1 to 4 are under it (merged).
Steps 5 and 6 (`fix/lead-closes-teammate-tasks`) are not, and no remote branch holds them.

### Commit Sequence

| Order | Commit Message | State | Depends On | Rollback Safe |
|---|---|---|---|---|
| 1 to 4 | Steps 1 to 4 (7.4.8 to 7.4.11) | merged, leave as they are | in table order | Step 4 alone yes; steps 1 to 3 only after step 4 |
| P | `refactor(review): the team wait step has one source` (7.4.12) | new, inserted before step 5 | 4 | Only with 5 and 6 |
| 5 | `fix(review): the lead tracks teammates by their report` (7.4.13) | rewrite `19048d5` | P | Only with 6 |
| 6 | `fix(agents): TaskUpdate leaves the tool lists` (7.4.14) | keep `3f00e8d`, rebased | 5 | Yes |
| 7 | `fix(review): the team commands work without a shared task list` (7.4.15) | new | 5 | Yes |
| 8 | `docs(plans): agent-tools-key open point and commit plan` | new | 7 | Yes |

The order of steps 1 to 4 is right: each list is corrected before the rename enforces it.

### Commit Details

#### Commit P: the wait step in one partial
"Refactoring 1" under "Preparatory Refactoring", placed before step 5 so that step 5 changes the
wait rule once and no later commit corrects it. Files, checks and risk are listed there; the text it
moves is the wait step as it stood before step 5. It also needs `build_plugin_hooks.py` and its own
version bump, so `plugin.json` conflicts while steps 5 and 6 are rebased; resolve to the versions
in the table.

#### Commit 5: rewrite of step 5
**Why a rewrite**: the "Open" point is a defect in step 5's own sentence, and step 5 is unmerged. A
new commit on top would be a fix-up of own unmerged work.
**Files**:
- `plugins/requirements-framework/commands/{arch-review,deep-review,pre-commit}.md.j2` and `.md`
- `hooks/test_requirements.py` (`test_review_lead_closes_the_teammates_tasks`)

**Change**: the wait step goes on until every teammate has reported or timed out. Closing a task is
conditional: "with a shared task list, mark its task complete with TaskUpdate". "Use TaskList
periodically" gets the same condition. Both go into `partials/review_team_wait.j2` (commit P).
**Test**: red first. The test now pins the literal `mark its task complete yourself with TaskUpdate`;
change it to require the report-based wait and the condition. With a partial, assert that text on the
rendered `.md` only. Run `uv run python scripts/render_prompts.py --check`.
**Check after the rewrite**: `conflicts()` is empty; step 6 edits the same test function. Update the
hashes in the step table.

#### Commit 7: team and task list are optional
**Why separate**: the `TeamCreate`, `TaskCreate` and `TeamDelete` steps are older than this branch.
**Files**:
- the same six command files
- `hooks/test_requirements.py` (new test, registered in `main()`)
- `plugins/requirements-framework/.claude-plugin/plugin.json` (7.4.15)

**Change**: Step 3 (`/deep-review`: Step 4) and cleanup say what to do without `TeamCreate`: spawn the
teammates into the implicit team, create no tasks, skip `TeamDelete`. `/pre-commit` has a
fallback to subagents when `TeamCreate` fails; decide whether a missing tool takes that route (it
does as written) or the implicit team.
**Test**: red first. Each of the three rendered commands names the route without `TeamCreate`.
Then `render_prompts.py --check`, and one live `/arch-review` with the dev build.

#### Commit 8: docs
**Files**: this plan file, and the round 2 review report under
`docs/reviews/2026-12-31-agent-tools-key/`.

### Test Strategy
- At each rewritten or new commit: `uv run python hooks/test_requirements.py`,
  `uv run ruff check .`, `uv run python scripts/render_prompts.py --check`.
- `uv run python scripts/build_plugin_hooks.py` at commit P (the partial is bundled).

### Notes
- Commit 7 covers more than "Open" names. If it stays out of this branch, say so under
  "Left as it is"; commit 5 still stands on its own.
- Removing Agent Teams calls altogether would touch ADR-012 and is not part of this plan.
- Whether other sessions still have `TeamCreate` and `TaskUpdate` is not verified; the
  conditional wording holds either way.

## Preparatory Refactoring

> Steps 1 to 6 are committed and need no preparation any more. This one prepares the change that the
> "Open" section still asks for, and is committed separately, before it.

### Refactoring 1: the team lifecycle text has one source
- **Pattern**: Normalize Before Expanding
- **Current state**: `/arch-review`, `/deep-review` and `/pre-commit` each carry their own copy of the
  team steps that name `TeamCreate`, `TaskUpdate`, `TaskList` and `TeamDelete`. Step 5 had to edit the same
  two sentences in all three; the fix for "Open" would touch the create, wait and cleanup steps of each.
- **Target state**: the wait step's shared text is one partial, `partials/review_team_wait.j2`, next to
  `review_output_dir.j2`, which the three commands already include. The rendered text stays the same, apart
  from whitespace. Each command keeps its own timeouts. The fix for "Open" then changes the wait rule once.
- **Files**: `hooks/lib/llm/prompts/partials/review_team_wait.j2` (new), the three `commands/*.md.j2` and
  their renderings, `tests/test_partials.py`, the plugin bundle, `plugin.json`
- **Effort**: Small (< 30 min)
- **Risk**: Low (`test_review_lead_closes_the_teammates_tasks` checks the rendered commands; its `.md.j2`
  half must then check the include instead of the sentence)
- **Verification**: `render_prompts.py --check`, both test suites, and a diff of the three rendered `.md` files

### Skip Conditions
- Skip it if "Open" is resolved by deleting the task-list instructions instead of rewording them.

## Verdict

BLOCKED

The blocking point 1 below is answered by steps A, P, 5 and 7 (see "Decided"); the verdict stays
BLOCKED until a re-review says otherwise.

Second review, 2027-01-01T08:38:30Z, detached HEAD at `3f00e8d` (bookmark
`fix/lead-closes-teammate-tasks`). Report: `docs/reviews/2026-12-31-agent-tools-key/RAPPORT.md`.

What blocks, in the order to resolve it:

1. The three team commands require lead tools (`TeamCreate`, `TaskCreate`, `TaskUpdate`, `TaskList`,
   `TeamDelete`) that a session may not have, and step 5 added one such dependency. Decide how a
   review team works without them, amend ADR-012, then change the commands (commit plan: P, 5, 7).
2. The breaking change (lists now enforced) is only partly tested: steps 1 to 3 have no regression
   test, and the context7 prefix breaks installs with the other plugin name.

Resolved during the review: `sentry-triage.md.j2:48` no longer tells the agent to mark its task
complete, and the test applies its pattern to agent prompts (folded into step 5, `19048d5`).
