---
name: arch-review
description: "Multi-perspective team-based architecture review with agent debate and commit planning"
argument-hint: "[plan-file-path]"
allowed-tools: ["Bash", "Glob", "Grep", "Read", "Write", "Task", "TeamCreate", "TeamDelete", "SendMessage", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"]
git_hash: 52b3efd
---

> **Workflow position**: invoked by `/req validate` (the Validate team node). Run directly to override the conductor.

# Architecture Review — Team-Based Multi-Perspective Assessment

Team-based architecture review where agents debate architectural implications of a plan and generate an atomic commit strategy.
Satisfies the single Validate gate: `plan_validated`.

**See ADR-012 for design rationale.**

## Deterministic Execution Workflow

You MUST follow these steps in exact order. Do not skip steps or interpret - execute as written.

## Step 0: Resolve Plan File

If `$ARGUMENTS` is provided, treat it as the plan file path:

```bash
if [[ -n "$ARGUMENTS" ]]; then
  PLAN_FILE="$ARGUMENTS"
else
  # Search conventional plan directories, most-recently-modified first.
  PLAN_FILE="$(ls -t docs/plans/*.md .claude/plans/*.md ~/.claude/plans/*.md 2>/dev/null | head -1)"
fi

if [[ -z "$PLAN_FILE" ]] || [[ ! -f "$PLAN_FILE" ]]; then
  echo "No plan file found. Pass a path or create one under docs/plans/, .claude/plans/, or ~/.claude/plans/." >&2
  exit 2
fi

echo "Reviewing plan: $PLAN_FILE"
```

Pass `$PLAN_FILE` to every teammate / subagent prompt — they should read the plan from that exact path.

### Step 1: Locate Plan File

`$PLAN_FILE` is already resolved by Step 0. Read its content for use in teammate prompts.

Output: "Found plan file: $PLAN_FILE"

### Step 1b: Resolve the Review Directory

## Where the reports go

Before dispatching any agent, resolve one review directory, `REVIEW_DIR`:

1. If the project describes its docs layout, follow it, including its naming. That can be a `docs/README.md`
   that says where reviews go, or a CLAUDE.md that names the docs location. The location may be outside the
   code repo, for example per ticket `tickets/<KEY>/reviews/<name>/`. Take the ticket key from the
   command's argument or from the branch name (such as `ATE-123`). Work that has its own folder in that
   layout without a key, such as an internal ticket folder, goes in that folder's `reviews/<name>/`. If the
   layout needs a key and none can be found, ask the user rather than guess.
2. Otherwise use `docs/reviews/<YYYY-MM-DD>-<branch>/` in the code repo.

`<name>` is `pr-<n>` when a pull request is reviewed, otherwise the command's name (such as `deep-review`).

Inside `REVIEW_DIR`:

- `RAPPORT.md` is the synthesis this command writes at the end, after the final verdict.
- `agents/<agent-name>.md` is each agent's own report, written by the agent. Give every agent you dispatch
  the line `REPORT FILE: <REVIEW_DIR>/agents/<agent-name>.md` in its prompt, and read its report from that
  file instead of from its message.

If `RAPPORT.md` already exists, this is a re-review. Add a dated section at the top of `RAPPORT.md` instead
of a new folder. The agent files are overwritten, so if the layout's repo is versioned, commit the previous
round first. When the layout says its docs are committed, commit the review there once it is complete.

Here `<name>` is `arch-review`. When the plan already lives in the project's docs layout (for example
`tickets/<KEY>/plans/<topic>/plan.md`), the review belongs to that same ticket.

### Step 2: Locate Project ADRs

```bash
# Find ADR directory
ADR_DIR=""
if [ -d "docs/adr" ]; then
  ADR_DIR="docs/adr"
elif [ -d "adr" ]; then
  ADR_DIR="adr"
fi
```

If ADR_DIR found, list the ADR files for teammate context. Otherwise note "No ADR directory found."

### Step 2.5: Check Conditional Agent Availability

```bash
which codex 2>/dev/null
cat .claude/requirements.yaml .claude/requirements.local.yaml 2>/dev/null | grep -qE '^sentry:' && echo HAS_SENTRY
```

Set flags:
- **HAS_CODEX** = true if `which codex` succeeds (exit code 0)
- **HAS_SENTRY** = true if a top-level `sentry:` block exists in `.claude/requirements.yaml` or `.claude/requirements.local.yaml` (MCP availability is checked by the agent itself — it skips gracefully)

### Step 3: Create Architecture Team

If you do not have `TeamCreate` (the session has one implicit team and no shared task list), that is
not a failure: create no team and no tasks, and take the task list below as your own list of the
teammates to spawn. Spawn each one as a named agent in the next step, into the implicit team;
`SendMessage` reaches it by that name, so cross-validation works as described.

Use TeamCreate:
```
team_name: "arch-review-{timestamp}"
description: "Multi-perspective architecture review with commit planning"
```

Where `{timestamp}` is the current Unix timestamp.

Create tasks on the shared task list:

1. **Task**: "ADR compliance review" — assigned to adr-guardian
2. **Task**: "Breaking change analysis" — assigned to backward-compatibility-checker
3. **Task**: "Testability assessment" — assigned to tdd-validator
4. **Task**: "SOLID principles review" — assigned to solid-reviewer
5. **Task**: "Preparatory refactoring analysis" — assigned to refactor-advisor
6. **Task**: "Atomic commit strategy" — assigned to commit-planner
7. **Task**: "Codex architecture analysis" — assigned to codex-arch-reviewer, ONLY if HAS_CODEX is true
8. **Task**: "Sentry issue triage" — assigned to sentry-triage, ONLY if HAS_SENTRY is true
9. **Task**: "Synthesize architectural assessment" — blocked by all above, assigned to lead

### Step 4: Spawn Teammates

For each review task (NOT the synthesis task), spawn a teammate. Every prompt below, except the
commit-planner's (its output goes into `$PLAN_FILE`), ends with its own line
`REPORT FILE: <REVIEW_DIR>/agents/<agent-name>.md` (`<agent-name>` is the `subagent_type` without the
`requirements-framework:` prefix), and "Share findings via SendMessage" then means: write the full report
to that file and send only its path, the counts and the verdict.

**adr-guardian teammate**:
- `subagent_type`: "requirements-framework:adr-guardian"
- `name`: "adr-guardian"
- `prompt`: Pass the plan file path `$PLAN_FILE`, ADR directory listing, and instruction:
  "Read the plan from `$PLAN_FILE`. Review this plan against all project ADRs. Check for violations, missing ADRs, and compliance gaps. Share findings via SendMessage with severity levels."

**backward-compatibility-checker teammate**:
- `subagent_type`: "requirements-framework:backward-compatibility-checker"
- `name`: "compat-checker"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Analyze this plan for breaking changes: renamed fields, removed APIs, changed schemas, migration needs. Share findings via SendMessage with severity levels."

**tdd-validator teammate**:
- `subagent_type`: "requirements-framework:tdd-validator"
- `name`: "tdd-validator"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Assess the testability of this plan: Does it include test strategy? Are breaking changes covered by tests? Does the TDD sequence account for all components? Share findings via SendMessage."

**solid-reviewer teammate**:
- `subagent_type`: "requirements-framework:solid-reviewer"
- `name`: "solid-reviewer"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Assess this plan for SOLID principles violations with Python focus. Scale strictness to plan size (1-2 files: SRP only, 3-5: SRP+DIP, 6+: full SOLID). Share findings via SendMessage with severity levels."

**refactor-advisor teammate**:
- `subagent_type`: "requirements-framework:refactor-advisor"
- `name`: "refactor-advisor"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Analyze this plan and the existing codebase to identify preparatory refactoring opportunities — structural improvements to existing code that would make the planned change easier to implement. Add a '## Preparatory Refactoring' section to `$PLAN_FILE` using the Edit tool. Share findings via SendMessage with severity levels."

**commit-planner teammate**:
- `subagent_type`: "requirements-framework:commit-planner"
- `name`: "commit-planner"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Analyze this plan and generate an atomic commit strategy. Break the implementation into small, focused, independently-testable commits. For each commit: title, files changed, what to test. Append the commit strategy to `$PLAN_FILE` using the Edit tool. Share a summary via SendMessage."

**codex-arch-reviewer teammate** (ONLY if HAS_CODEX is true):
- `subagent_type`: "requirements-framework:codex-arch-reviewer"
- `name`: "codex-arch-reviewer"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Analyze the architecture of the code changes on this branch using OpenAI Codex CLI. The plan file is at `$PLAN_FILE`. Focus on coupling/cohesion, module dependencies, API surface design, scalability, and separation of concerns. Share findings via SendMessage with severity levels."

**sentry-triage teammate** (ONLY if HAS_SENTRY is true):
- `subagent_type`: "requirements-framework:sentry-triage"
- `name`: "sentry-triage"
- `prompt`: Pass the plan file path `$PLAN_FILE` and instruction:
  "Read the plan from `$PLAN_FILE`. Check Sentry for unresolved issues in the files this plan modifies, per your agent instructions. Share findings via SendMessage with severity levels — also when you skip."

Launch all teammates in a SINGLE message (parallel execution).

### Step 5: Wait for Reviews

Wait until every teammate you spawned has reported. A teammate has reported when its report message
arrives, when its report file exists, or when it finishes without either:
- Keep your own list of the teammates you spawned and tick each one off as it reports
- Teammates will send findings via automatic message delivery
- A teammate cannot mark its own task complete (no subagent gets TaskUpdate). If you created tasks
  on a shared task list, mark its task complete yourself with TaskUpdate when it reports. Without a
  task list there is nothing to close: the report is the completion signal
- Allow up to 120 seconds per teammate (240 for sentry-triage — it makes remote Sentry MCP queries)
- If a teammate times out, note the gap and proceed

### Step 6: Synthesis (Lead)

Read every teammate's findings from its report file in `<REVIEW_DIR>/agents/` (the commit-planner's from
`$PLAN_FILE`). If a file is missing, ask that teammate for its report and write the reply there yourself.
Perform architectural synthesis:

1. **Cross-reference ADR findings with breaking changes**:
   - If ADR guardian flags a decision violation AND compat-checker confirms a breaking change: escalate to CRITICAL
   - If ADR guardian finds no relevant ADR for a new pattern: recommend new ADR

2. **Validate TDD coverage of breaking changes**:
   - If compat-checker identifies breaking changes AND tdd-validator finds no test plan for those changes: flag as CRITICAL gap

3. **Cross-reference SOLID findings**:
   - If solid-reviewer flags DIP violation AND tdd-validator finds untestable components: escalate to CRITICAL
   - If solid-reviewer flags SRP violation AND compat-checker finds wide blast radius: escalate to CRITICAL
   - If adr-guardian approves but solid-reviewer raises concern: note but don't escalate (ADR takes precedence)

4. **Cross-reference refactoring findings**:
   - If solid-reviewer flags violation in same region as refactor-advisor suggestion: corroborate — "SOLID issue confirms refactoring need"
   - If tdd-validator finds test gap in code targeted for refactoring: escalate refactoring priority — "Harden Before Depending applies"
   - If compat-checker identifies breaking change addressable via preparatory refactoring: note opportunity — "Prep refactoring can ease migration"
   - If refactor-advisor suggests prep commits: note that commit-planner should sequence them before feature commits

5. **Cross-reference Codex architecture findings** (only if codex-arch-reviewer participated):
   - If codex-arch-reviewer flags coupling issue AND solid-reviewer flags DIP violation in same region: escalate to CRITICAL — "External AI confirms design principle violation"
   - If codex-arch-reviewer flags module dependency concern AND compat-checker identifies breaking change in same module: escalate to CRITICAL — "Dependency concern amplified by breaking change"
   - If codex-arch-reviewer identifies issue AND no other agent flagged the same region: keep as standalone with "verify manually — external AI unique finding" note
   - If codex-arch-reviewer flags separation of concerns AND refactor-advisor suggests restructuring for same code: corroborate — "AI and refactoring analysis agree on structural issue"

6. **Cross-reference Sentry triage findings** (only if sentry-triage participated):
   - If sentry-triage flags an unresolved issue in a region another agent also flags: escalate to CRITICAL — "Production evidence confirms the concern"
   - If sentry-triage flags a CRITICAL issue in a touched file no other agent flagged: keep as standalone IMPORTANT — "Known production error in code being modified — plan should fix or consciously defer it"
   - If sentry-triage reports SKIPPED or CLEAN: note the status; no escalation

7. **Produce unified verdict**:
   - **APPROVED**: Plan aligns with ADRs, breaking changes are acceptable and tested
   - **BLOCKED**: Unresolvable ADR violations or untested breaking changes
   - **ADR_REQUIRED**: Plan introduces new patterns needing documented decisions

### Step 6.5: Persist Plan Artifact

After determining the verdict, PERSIST the reviewed plan to disk so the requirements-framework plan-evidence gate can find it. Write to `.claude/plans/<YYYY-MM-DD>-<slug>.md` (run `mkdir -p .claude/plans` first to create the directory if needed). If `$PLAN_FILE` already lives under `.claude/plans/`, reuse and update that file in place rather than creating a duplicate; otherwise derive `<slug>` from the plan title and `<YYYY-MM-DD>` from `date -u +%Y-%m-%d`.

The persisted file MUST contain:

- A `## Commit Plan` section holding the atomic commit breakdown produced by the commit-planner agent (one entry per commit: title, files changed, what to test).
- A `## Verdict` section whose body is the actual verdict. Write `APPROVED` **only** when the verdict is genuinely APPROVED, followed by a one-line stamp `Reviewed: <branch> @ <ISO time>` (branch from `git rev-parse --abbrev-ref HEAD`, time from `date -u +%Y-%m-%dT%H:%M:%SZ`). If the verdict is `BLOCKED` or `ADR_REQUIRED`, write that verdict honestly — never write `APPROVED` for a non-approved review — so the plan-evidence gate stays CLOSED until the issues are resolved.

This persisted `## Verdict APPROVED` artifact is what satisfies the requirements-framework `plan_validated` gate; a BLOCKED review intentionally leaves the gate closed.

Also write the report in the Output Format below to `<REVIEW_DIR>/RAPPORT.md` (a re-review adds a dated
section at the top, see Step 1b).

### Step 7: Auto-satisfy

If verdict is APPROVED, the framework's PostToolUse hook (`auto-satisfy-skills.py`) auto-satisfies `plan_validated` on this command's completion — you do **not** run `req satisfy` (it is a user-only action the permission layer blocks). Output: "Validate gate `plan_validated` satisfied."

### Step 8: Cleanup

1. Send shutdown_request to all remaining teammates
2. Wait briefly for responses
3. If you created a team with TeamCreate, use TeamDelete to clean up team resources; without one there is nothing to delete

## Output Format

```markdown
# Architecture Review — Team Assessment

## Plan
[Plan file path and summary]

## Team
- adr-guardian: [status]
- backward-compatibility-checker: [status]
- tdd-validator: [status]
- solid-reviewer: [status]
- refactor-advisor: [status]
- commit-planner: [status]
- codex-arch-reviewer: [status or "skipped (CLI not available)"]
- sentry-triage: [status or "skipped (<reason>)"]

## ADR Compliance
[Findings from adr-guardian, cross-referenced with other agents]

## Breaking Changes
[Findings from backward-compatibility-checker]

## Testability
[Findings from tdd-validator, cross-referenced with breaking changes]

## SOLID Principles
[Findings from solid-reviewer, cross-referenced with other agents]

## Preparatory Refactoring
[Findings from refactor-advisor, cross-referenced with SOLID/TDD/compat findings]

## Codex Architecture Analysis
[Findings from codex-arch-reviewer, cross-referenced with other agents, or "skipped (CLI not available)"]

## Known Production Issues (Sentry)
[Findings from sentry-triage, cross-referenced with other agents, or "skipped (<reason>)"]

## Cross-Validated Findings
- [Findings confirmed or disputed across agents]

## Verdict
[APPROVED / BLOCKED / ADR_REQUIRED]

## Recommendations
- [Specific actions to resolve any issues]
```

## Usage

```bash
/requirements-framework:arch-review                    # Auto-discover plan
/requirements-framework:arch-review path/to/plan.md    # Explicit plan file
```

