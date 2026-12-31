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
