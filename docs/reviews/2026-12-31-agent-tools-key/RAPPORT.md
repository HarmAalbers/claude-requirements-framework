# Architecture Review — Team Assessment, round 2 (2027-01-01)

Reviewed 2027-01-01 (08:38 UTC), detached HEAD at `3f00e8d` (bookmark `fix/lead-closes-teammate-tasks`).
Round 1 (2026-12-31) follows below, unchanged.

## Plan

`.claude/plans/2026-12-31-agent-tools-key.md`: the agents' tool lists move from `allowed-tools` to `tools`,
the key Claude Code reads, after correcting the lists that enforcement would break. Six steps, all
committed: steps 1 to 4 are merged (7.4.8 to 7.4.11); steps 5 and 6 (7.4.12, 7.4.13) are local and move
the closing of a teammate's task to the lead.

## How this round ran

- **Build**: the session loaded the installed plugin 7.4.11, not the dev build. The agents therefore ran
  the 7.4.11 prompts (three still said "Mark your task complete via TaskUpdate"), and the lead followed the
  7.4.11 command, with the teammate prompts taken from the working copy. This round is a review of the
  plan and the code, and a live check of 7.4.11 only. Steps 5 and 6 have no live check yet.
- **Lead tools**: the lead had no `TeamCreate`, `TaskCreate`, `TaskUpdate`, `TaskList` or `TeamDelete`.
  Steps 3, 5 and 8 of the command could not be followed as written. The teammates were spawned as named
  background agents into the session's implicit team, and a review counted as done when its report
  message arrived.

## Team

| Teammate | Status | Counts (C / I / S) | Own verdict |
|---|---|---|---|
| adr-guardian | done | 0 / 2 / 2 | ISSUES FOUND, not blocked |
| backward-compatibility-checker | done | 0 / 3 / 2 | ISSUES FOUND |
| tdd-validator | done | 0 / 3 / 2 | APPROVED |
| solid-reviewer | done | 0 / 2 / 2 | APPROVED |
| refactor-advisor | done; plan section added | 0 / 2 / 2 | REFACTORING RECOMMENDED |
| commit-planner | done; commit plan appended to the plan | n/a | order of the six steps sound |
| codex-arch-reviewer | done on the third Codex run (two were killed, exit 137, cause unknown) | 1 / 4 / 2 | ISSUES FOUND |
| sentry-triage | skipped (no `sentry:` block in the requirements config) | | |

Models: sonnet for commit-planner and codex-arch-reviewer, opus for the others.

## Live check: tools each teammate had (installed 7.4.11)

| Teammate | Reported tools | Listed in 7.4.11 but missing | Sent message | Wrote report |
|---|---|---|---|---|
| adr-guardian | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| compat-checker | Bash, Read, Write, SendMessage | TaskUpdate, Glob, Grep | yes | yes |
| tdd-validator | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| solid-reviewer | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| refactor-advisor | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| commit-planner | Read, Edit, Glob, Grep, SendMessage | TaskUpdate | yes | n/a (plan) |
| codex-arch-reviewer | Bash, Read, Write, SendMessage | TaskUpdate, Glob, Grep | yes | yes |

- The lists are enforced: no teammate had a tool outside its list.
- `TaskUpdate` reached nobody, as in round 1. This confirms step 6.
- New: the two agents with `Bash` did not get `Glob` and `Grep`, although listed; the five without `Bash`
  did. In round 1 `compat-checker` reported having both. The cause is not established. Nothing was
  blocked, since both used `grep` through `Bash`.
- Both plan edits (refactor-advisor, commit-planner) were accepted this time.

## ADR Compliance

No ADR prohibition is violated (adr-guardian). Two gaps:

- **ADR-012 and ADR-007** (IMPORTANT, see Cross-Validated 1): the team commands and ADR-012 assume
  `TeamCreate` and a shared task list. ADR-012 asks for a fallback when `TeamCreate` fails; only
  `/pre-commit` has one, and ADR-012 item 8 says there is none since v4.0.0, so the ADR contradicts
  itself. ADR-012 needs an amendment before the commands change again.
- **ADR-009** (SUGGESTION): the change to `tools` has no dated "Amended" line, and its `adr-guardian`
  example lacks `Write` and `SendMessage`.

## Breaking Changes

No API, data or config migration. The compatibility surface is the agent frontmatter (24 lists go from
ignored to enforced) and the contract between the team commands and the Claude Code session.

- **IMPORTANT**: the team commands require lead tools the session lacks (Cross-Validated 1).
- **IMPORTANT**: the context7 prefix carries the plugin name. Agent, command and skill now name only
  `mcp__plugin_context7_context7__*`. With the `context7-plugin` plugin instead, `refactor-investigator`
  gets no context7 tools, and the command and skill no longer pre-approve them. Not run on such an install.
- **IMPORTANT**: this run is not a live check of steps 5 and 6; the three `refactor-*` agents have never
  been dispatched under enforcement.
- **SUGGESTION**: the changelog does not say that agent tool lists are now enforced.
- **SUGGESTION**: `refactor-advisor.md:139` asks about the git log; the agent has no shell.

Checks run by compat-checker: `hooks/test_requirements.py` 1736/1741 (the 5 known local-only failures),
`tests/test_partials.py` 87/87, `render_prompts.py --check` fresh, `ruff check .` clean.

## Testability

tdd-validator approves the strategy (test-first, tests wired into `main()` and CI), with three gaps:

- **IMPORTANT**: the step 5 test missed `sentry-triage.md.j2:48` (resolved, see below).
- **IMPORTANT**: steps 1 to 3 have no regression test. Nothing fails when a teammate's list loses
  `SendMessage`, when `refactor-executor` loses `Read`, or when the old context7 prefix returns. Proposed:
  `test_agents_list_the_tools_their_role_needs` and `test_context7_tools_are_named_as_registered`.
- **IMPORTANT**: the open point has no test plan, and the step 5 test pins the sentence in question
  (`mark its task complete yourself with TaskUpdate`), so any fix starts with that test.

## SOLID Principles

No egregious violation; prompt and frontmatter edits only.

- **ISP, IMPORTANT**: one prompt asked for an action its tool list does not offer (`sentry-triage:48`, resolved).
- **DIP, IMPORTANT**: "the review is finished" is defined as task-list state, a harness detail the lead
  may lack. What the commands need is the report message or file, which exist without a task list.
- **SUGGESTION**: two test comments are out of date (`hooks/test_requirements.py`, the docstring saying the
  lead "has the tool"; `tests/test_partials.py:220`).

## Preparatory Refactoring

- **IMPORTANT, Normalize Before Expanding**: the wait step is written out in three commands (Shotgun
  Surgery: one decision, three templates, three renderings, one test). Move it to
  `partials/review_team_wait.j2` before the open point is fixed. Added to the plan as
  `## Preparatory Refactoring`.
- **SUGGESTION**: settle the missing-`TeamCreate` path in the same fix, one rule for all three commands.
- **SUGGESTION**: one frontmatter reader for the prompt tests, requiring a non-empty `tools` list.

## Codex Architecture Analysis

- **CRITICAL**: review orchestration depends on lead tools that may not exist (Cross-Validated 1).
- **IMPORTANT**: `sentry-triage` skip path (resolved).
- **IMPORTANT, unique, verified by the lead**: `skills/refactor-orchestration/orchestrator-prompt-template.md:165`
  tells the executor "DO NOT read any files or grep the codebase", while step 3 gave it `Read` because
  `Edit` refuses an unread file. An obedient executor has its `Edit` refused.
- **IMPORTANT, unique, verified by the lead**: `partials/review_report_file.j2` says "Write only that
  file", while `/arch-review` asks `refactor-advisor` and `commit-planner` to Edit the plan. Fix proposed
  by Codex: in team reviews the lead is the only plan writer.
- **IMPORTANT, carried over, harness behaviour not verified**: `refactor-analyzer` needs
  `AskUserQuestion`, which a subagent may not get.
- **SUGGESTION**: one source for the wait rule; assert non-empty lists and per-role tools.

## Known Production Issues (Sentry)

Skipped: the project has no `sentry:` block.

## Cross-Validated Findings

1. **The team commands depend on lead tools that may be absent: CRITICAL.** Raised by all seven
   teammates and seen by the lead in this run. Codex flags the dependency and solid-reviewer flags DIP in
   the same lines (`arch-review.md.j2:83,163-169,233` and the same steps of the other two commands), which
   is the command's rule for escalation. adr-guardian and compat-checker add that ADR-012 needs amending
   and that only `/pre-commit` has a fallback. Step 5 added to it by telling the lead to use `TaskUpdate`.
   In practice the review still completes, because reports arrive through `SendMessage`.
2. **Breaking change only partly tested: CRITICAL gap** by the command's rule (compat-checker names a
   breaking change, tdd-validator finds no test for it): enforcement of the lists is tested for the key
   and for `TaskUpdate`, not for the tools each role needs (steps 1 to 3), and the context7 prefix is
   untested and install-dependent.
3. **`sentry-triage.md.j2:48` still told the agent to mark its task complete: resolved during the
   review.** Raised by five teammates. The test now applies its `told_to_close` pattern to agent prompts
   (red on exactly the two `sentry-triage` files), the clause is gone, and the change is folded into step
   5 (`19048d5`). Suite after it, on step 6: 1786/1791 with the 5 known local-only failures, renders
   fresh, ruff clean.
4. **One source for the wait step**: refactor-advisor, solid-reviewer, commit-planner and Codex agree.
   commit-planner sequences it before the rewrite of step 5.
5. **Not a live check of steps 5 and 6**: compat-checker, refactor-advisor and Codex each concluded this
   from their own prompts; the lead confirms (installed 7.4.11).
6. **Resolved since round 1**, confirmed by reading: `refactor-executor` has `Read`; the context7 names
   agree in agent, command and skill; ADR-009 names `tools`; the key test requires `tools`; `TaskUpdate`
   is out of every agent list and prompt.

## Verdict

**BLOCKED**

Two cross-validated CRITICAL points remain (1 and 2 above). Neither calls for reverting a step: steps 1
to 6 are sound as far as they go. The validate gate `plan_validated` stays closed.

## Recommendations

1. Decide how a review team works without `TeamCreate` and a shared task list, and amend ADR-012 in its
   own commit. Recommended by four reviewers: the lead tracks the teammates it spawned, a review is done
   when its report message or file arrives, and task tools are used only where they exist.
2. Then follow the commit plan in the plan file: P (wait step in one partial), rewrite of step 5 (test
   first, it pins the old sentence), step 6 rebased, 7 (create and cleanup steps without `TeamCreate`).
3. Add the two tests for steps 1 to 3, and decide on the context7 prefix: list both, or document
   `context7` as the required plugin.
4. Correct `orchestrator-prompt-template.md:165`, and settle who writes the plan in a team review
   (`review_report_file.j2` against the plan edits).
5. Small: ADR-009 "Amended" line and example, the changelog line, the two stale test comments,
   `refactor-advisor.md:139`.
6. Run `/arch-review` once in a session started with `--plugin-dir` on this repo, confirm the version
   first, and dispatch the three `refactor-*` agents once each.

---

# Architecture Review — Team Assessment

Reviewed 2026-12-31 (13:22 UTC), detached HEAD at `59b4753`. Because HEAD is detached there is no branch
name; the review directory is named after the plan instead (`2026-12-31-agent-tools-key`).

## Plan

`.claude/plans/2026-12-31-agent-tools-key.md`: rename the agents' frontmatter key `allowed-tools` to `tools`
(the key Claude Code reads), after correcting the lists that would break once enforced: the `/arch-review`
teammates gain `SendMessage` and `TaskUpdate`, and `refactor-investigator` gets the context7 names as installed.

The three steps are already committed (`d502b3d` 7.4.8, `1385f21` 7.4.9, `59b4753` 7.4.10). This review
therefore ran after implementation, and it is itself the live check the plan names ("checked by running
`/arch-review` with the dev build").

## Team

| Teammate | Status | Counts (C / I / S) | Own verdict |
|---|---|---|---|
| adr-guardian | done | 0 / 3 / 3 | ISSUES FOUND, not blocked |
| backward-compatibility-checker | done | 0 / 4 / 2 | ISSUES FOUND |
| tdd-validator | done | 0 / 2 / 2 | APPROVED |
| solid-reviewer | done | 0 / 3 / 2 | APPROVED |
| refactor-advisor | done; plan section not added (Edit on the plan denied) | 0 / 2 / 2 | REFACTORING RECOMMENDED |
| commit-planner | done; commit plan not appended (Edit on the plan denied) | n/a | order sound |
| codex-arch-reviewer | done (model: sonnet; the others opus) | 0 / 3 / 2 | ISSUES FOUND |
| sentry-triage | skipped (no `sentry:` block in the requirements config) | | |

Reports: `agents/<agent-name>.md` in this directory. The commit-planner has no report file by design; its
commit plan is copied below.

## Live check: tools each teammate actually had

| Teammate | `tools:` in its agent file | Tools it reported | Listed but missing | Sent message | Wrote report file |
|---|---|---|---|---|---|
| adr-guardian | Read, Edit, Write, Glob, Grep, SendMessage, TaskUpdate | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| compat-checker | Bash, Read, Write, Glob, Grep, SendMessage, TaskUpdate | Bash, Read, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| tdd-validator | Read, Edit, Write, Glob, Grep, SendMessage, TaskUpdate | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| solid-reviewer | Read, Edit, Write, Glob, Grep, SendMessage, TaskUpdate | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| refactor-advisor | Read, Edit, Write, Glob, Grep, SendMessage, TaskUpdate | Read, Edit, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |
| commit-planner | Read, Edit, Glob, Grep, SendMessage, TaskUpdate | Read, Edit, Glob, Grep, SendMessage | TaskUpdate | yes | n/a (none by design) |
| codex-arch-reviewer | Bash, Read, Write, Glob, Grep, SendMessage, TaskUpdate | Bash, Read, Write, Glob, Grep, SendMessage | TaskUpdate | yes | yes |

What this shows:

- **The lists are enforced.** No teammate had a tool outside its list (the five plan reviewers had no Bash).
  The rename works.
- **`SendMessage` arrives; `TaskUpdate` does not, for 7 of 7.** The lead marked tasks #1 to #5 and #7
  complete itself. The cause is not established. One candidate: in the lead's session `TaskUpdate` is a
  deferred tool that had to be loaded through `ToolSearch`, and no teammate has `ToolSearch`.
- **Two Edits on the plan file were denied** by the permission system (refactor-advisor, commit-planner),
  while `Edit`/`Write` on the report files worked. So `/arch-review`'s instruction to those two agents to
  edit `$PLAN_FILE` did not work in this (non-interactive) run. The lead did not paste their sections into
  the plan on their behalf; the texts are in `agents/refactor-advisor.md` and below.

## ADR Compliance

No ADR prohibition is violated (ADR-006, 007, 012, 013, 014, 015, 021 checked in full).

- **IMPORTANT: ADR-009 still prescribes `allowed-tools` for an agent** (`docs/adr/ADR-009-agent-auto-fix-plan-validation.md:25,99`).
  An agent copied from its example gets every tool, and the new test contradicts the ADR. Amend it in its own
  commit; no new ADR is needed. Confirmed by compat-checker, commit-planner and Codex.
- ADR-012 (agent teams): the direction is right, but `TaskUpdate` does not reach the teammates (see above).
- ADR-014 (refactor orchestration): the executor is at risk, see Breaking Changes.

## Breaking Changes

No API, schema or data migration. The break surface is: 24 tool lists go from ignored to enforced.

- **IMPORTANT: `refactor-executor` keeps `Edit`, `Write`, `Bash` without `Read`.** `Edit` refuses a file that
  was not read, and pasted contents may not count as a read. Until now the executor inherited `Read`. Its
  main job (editing existing files) may fail or fall back to shell edits. Inferred from the tool
  descriptions by four teammates; not run. Codex judged the list consistent with the dispatch protocol, so
  only a live dispatch settles it.
- **IMPORTANT: the context7 prefix depends on which context7 plugin is installed.** Both
  `context7@anthropic-plugin-directory` and `context7-plugin@context7-marketplace` exist; the old name
  matches the second. With only that one installed, the enforced list leaves `refactor-investigator` without
  context7. The command and skill of the same workflow still pre-approve only the old name.
- **IMPORTANT: the live check covers at most 8 of 25 agents.** The three `refactor-*` agents, where the open
  questions are, are never dispatched by `/arch-review`. `refactor-analyzer` relies on `AskUserQuestion`,
  which a subagent may not get (pre-existing, flagged by compat-checker and Codex).
- SUGGESTION: five plan reviewers lose `Bash`; only `refactor-advisor.md:139` (a git-log question) needs it.
- SUGGESTION: `CHANGELOG.md` `[Unreleased]` does not mention that lists are now enforced.

Verified by compat-checker: the rename is complete, no code reads `allowed-tools` from an agent,
`hooks/test_requirements.py` 1574/1579 (the 5 known local-only failures), `tests/test_partials.py` 87/87,
`render_prompts.py --check` fresh.

## Testability

- **IMPORTANT: steps 1 and 2 have no regression test.** Nothing fails when a teammate's list loses
  `SendMessage`/`TaskUpdate` or when an old context7 name returns.
- **IMPORTANT: the key test only checks that `allowed-tools` is absent.** An agent with no `tools` line, or a
  misspelled one (`tool:`), passes both tests and inherits every tool again: the plan's original problem.
  Fix: require a non-empty `tools` list on every agent except `sentry-triage`. Raised by five teammates.
- SUGGESTION: stale comment at `tests/test_partials.py:220` ("without SendMessage"); the plan says 24 agents,
  there are 25 (24 with a list).

## SOLID Principles

No class design is involved; nothing blocks. By analogy (a tool list is the agent's interface): the gaps
above (executor without `Read`, `TaskUpdate` not delivered) and Shotgun Surgery on the context7 name (three
sites, one corrected). `refactor-investigator` keeps `Bash`, so "read-only" stays partly a prompt rule.

## Preparatory Refactoring

The rename needed no preparation, and correcting the lists first was the right order. As follow-up commits:

1. `refactor-executor` can edit existing files under an enforced list (add `Read` if a live dispatch fails).
2. One frontmatter reader for the prompt tests (`tests/test_frontmatter.py` already parses YAML), with the
   stricter "non-empty `tools`" assertion.
3. The context7 names agree in the agent, the command and the skill.

The full proposed `## Preparatory Refactoring` section is in `agents/refactor-advisor.md`; it is not in the plan.

## Codex Architecture Analysis

Codex confirms three findings of the other teammates (tests permit unrestricted agents; context7 names
diverge; ADR-009) and adds:

- IMPORTANT (pre-existing, unique to Codex and compat-checker): `refactor-analyzer` lists `AskUserQuestion`,
  which subagents do not get; let it return proposals and have the orchestrator ask. Harness behaviour not
  independently checked: verify manually.
- SUGGESTION: 13 agents repeat one seven-tool list and 4 another, with no contract test per role.

## Known Production Issues (Sentry)

Skipped (no `sentry:` block in `.claude/requirements.yaml` or `.claude/requirements.local.yaml`).

## Cross-Validated Findings

| Finding | Raised by | Result |
|---|---|---|
| `TaskUpdate` listed but not delivered | all 7, observed live | **CRITICAL**: plan step 1 does not reach its goal; the plan's own live check fails on it |
| Enforced lists are a breaking change without a test for steps 1 and 2 | compat-checker + tdd-validator | **CRITICAL gap** (synthesis rule: breaking change without test plan) |
| `refactor-executor` without `Read` | adr-guardian, compat-checker, solid-reviewer, refactor-advisor; Codex disagrees | IMPORTANT, disputed: settle with one live dispatch |
| Key test passes without any `tools` line | adr-guardian, tdd-validator, solid-reviewer, refactor-advisor, Codex | IMPORTANT, corroborated |
| Old context7 names in command and skill; prefix differs per install | all 7 (the per-install prefix: compat-checker only) | IMPORTANT, corroborated |
| ADR-009 documents the ignored key | adr-guardian, compat-checker, commit-planner, Codex | IMPORTANT, corroborated |
| `refactor-analyzer` needs `AskUserQuestion` | compat-checker, Codex | IMPORTANT, pre-existing, unverified |

SOLID and refactoring findings point at the same regions (executor list, context7 names), which confirms the
refactoring need. No teammate asks for the rename to be reverted.

## Commit Plan (from commit-planner; not appended to the plan file)

All three commits are already on HEAD, in this order.

| Order | Commit | Message | Depends on | Rollback |
|---|---|---|---|---|
| 1 | `d502b3d` | fix(agents): arch-review teammates list SendMessage and TaskUpdate (7.4.8) | - | only after 3 is reverted |
| 2 | `1385f21` | fix(agents): refactor-investigator names the context7 tools as installed (7.4.9) | - | only after 3 is reverted |
| 3 | `59b4753` | fix(agents): tool lists go under `tools`, the key Claude Code reads (7.4.10) | 1, 2 | yes; revert this one alone to stop enforcement |

Per commit boundary: `uv run python scripts/render_prompts.py --check`, `uv run python hooks/test_requirements.py`,
`uv run python tests/test_partials.py`, `uv run ruff check .`. A missing tool found in the live check is a
new commit with its own version bump (7.4.11).

## Verdict

**BLOCKED**

The rename itself is correct and enforced, and nothing needs reverting. It is blocked on the definition of
APPROVED ("breaking changes are acceptable and tested"):

1. The plan's own live check fails: `TaskUpdate`, added in step 1, reached none of the seven teammates.
2. The enforced lists are a breaking change, and steps 1 and 2 plus 17 of the 25 agents have no test or live check.

Step 6.5 not done: the `## Verdict` and `## Commit Plan` sections are not in the plan file. The lead's write
to `.claude/plans/2026-12-31-agent-tools-key.md` was refused as well (a sensitive file in this
non-interactive session), and no other route was tried. The `plan_validated` gate stays closed, which is
what a BLOCKED verdict requires anyway.

## Recommendations

To unblock, in this order:

1. Find out why `TaskUpdate` does not reach a teammate that lists it (try `ToolSearch` in one agent's list and
   rerun). Then either make it reachable or change `/arch-review` Step 5 so the lead closes a task when the
   report message arrives. Record the outcome in the plan.
2. Dispatch `refactor-executor` once on an existing file, and `refactor-investigator` and `refactor-analyzer`
   once each, from the dev build. Add `Read` to the executor if its Edit is refused.
3. Strengthen the test: a non-empty `tools` list on every agent except `sentry-triage`; add the two tests
   tdd-validator proposes for steps 1 and 2.
4. Correct the context7 names in `commands/refactor-orchestrate` and `skills/refactor-orchestration/SKILL`
   (consider listing both prefixes), render, bump the version.
5. Amend ADR-009 (`tools` in both places) in its own commit; add a `### Changed` line to the changelog.
6. Decide whether `/arch-review` may tell refactor-advisor and commit-planner to edit the plan file, given
   that both Edits were denied here; then add their two sections to the plan.
