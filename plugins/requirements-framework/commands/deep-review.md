---
name: deep-review
description: "Cross-validated team-based code review with agent debate"
argument-hint: "[branch | a..b | PR#]"
allowed-tools: ["Bash", "Glob", "Grep", "Read", "Write", "Task", "TeamCreate", "TeamDelete", "SendMessage", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"]
git_hash: 52b3efd
---

> **Workflow position**: invoked by `/req review`. Run directly to override the conductor.

# Deep Review — Cross-Validated Team-Based Code Review

Team-based review where agents cross-validate findings and produce a unified verdict.

**See ADR-012 for design rationale.**

## Deterministic Execution Workflow

You MUST follow these steps in exact order. Do not skip steps or interpret - execute as written.

### Step 1: Resolve Review Scope

Execute this bash command:

```bash
${CLAUDE_PLUGIN_ROOT}/scripts/prepare-diff-scope "$ARGUMENTS"
```

The wrapper resolves `$ARGUMENTS` (empty / branch name / `a..b` range / PR number) and writes:
- `/tmp/review_scope.txt` — one changed file per line
- `/tmp/review.diff` — unified diff

On success it prints a single `Scope: <source> (<N> files, base=<ref>)` line.

If the wrapper exits non-zero (e.g., missing `gh` CLI for PR# argument, or base ref unavailable):
- Output the wrapper's stderr message to the user
- **STOP** — do not proceed with agent dispatch

If `/tmp/review_scope.txt` is empty:
- Output `No changes to review`
- **STOP**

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

Here `<name>` is `deep-review`, or `pr-<n>` when `$ARGUMENTS` is a PR number.

### Step 2: Check Conditional Agent Availability

```bash
which codex 2>/dev/null
```

Set flag:
- **HAS_CODEX** = true if `which codex` succeeds (exit code 0)

```bash
grep -qE '\.(tsx|jsx|css|scss)$' /tmp/review_scope.txt 2>/dev/null
```

Set flag:
- **HAS_FRONTEND** = true if the grep succeeds (frontend files found in scope)

### Step 3: Run Tool Validator (BLOCKING GATE — subagent)

This step uses a subagent (not a teammate) because it runs deterministic linters.

1. Use the Task tool to launch:
   - `subagent_type`: "requirements-framework:tool-validator"
   - `prompt`: "Run tool validation (pyright, ruff, eslint) on the changes. Report any CRITICAL issues.\nREPORT FILE: <REVIEW_DIR>/agents/tool-validator.md"

2. Wait for completion

3. If CRITICAL tool errors found:
   - Output the tool-validator findings
   - Output: "**FIX TOOL ERRORS FIRST** - Cannot proceed with team review until objective checks pass"
   - **STOP** - do not create team

### Step 4: Create Review Team

If you do not have `TeamCreate` (the session has one implicit team and no shared task list), that is
not a failure: create no team and no tasks, and take the task list below as your own list of the
teammates to spawn. Spawn each one as a named agent in the next step, into the implicit team;
`SendMessage` reaches it by that name, so cross-validation works as described.

Use TeamCreate to create the team:
```
team_name: "deep-review-{timestamp}"
description: "Cross-validated code review"
```

Where `{timestamp}` is the current Unix timestamp (use `date +%s` to get it).

Create tasks on the shared task list — core agents always run, conditional agents run when applicable:

1. **Task**: "Code quality review" — assigned to code-reviewer
2. **Task**: "Error handling audit" — assigned to silent-failure-hunter
3. **Task**: "Test coverage analysis" — assigned to test-analyzer
4. **Task**: "Backward compatibility check" — assigned to backward-compatibility-checker
5. **Task**: "Type design analysis" — assigned to type-design-analyzer
6. **Task**: "Comment accuracy check" — assigned to comment-analyzer
7. **Task**: "Codex AI review" — assigned to codex-reviewer, ONLY if HAS_CODEX is true
8. **Task**: "Frontend best practices review" — assigned to frontend-reviewer, ONLY if HAS_FRONTEND is true
9. **Task**: "Tenant isolation audit" — assigned to tenant-isolation-auditor
10. **Task**: "Application security audit" — assigned to appsec-auditor
11. **Task**: "Compliance audit (GDPR/AVG/NOvA)" — assigned to compliance-auditor
12. **Task**: "Cross-validate and synthesize findings" — blocked by all above tasks, assigned to lead

### Step 5: Spawn Teammates

For each review task (NOT the synthesis task), spawn a teammate via the Task tool.

**Standard preamble for ALL teammate prompts** (include at the top of each prompt):
```
You will review the scope in `/tmp/review_scope.txt` (changed files) and
`/tmp/review.diff` (unified diff). Focus strictly on files in the scope.
Do NOT run your own `git diff` — use the prepared scope files above.

You MUST use the standard output format from ADR-013. All findings must use:
- ### CRITICAL: [title] — for blocking issues
- ### IMPORTANT: [title] — for significant concerns
- ### SUGGESTION: [title] — for improvements
Each finding must have Location, Description, Impact, and Fix fields.
End with ## Summary containing counts and Verdict (ISSUES FOUND | APPROVED).
Write your complete report to the REPORT FILE below, then send the team lead
only its path, your counts and your verdict via SendMessage.
REPORT FILE: <REVIEW_DIR>/agents/<agent-name>.md
```

Fill in `<REVIEW_DIR>` from Step 1b and `<agent-name>` with the agent's `subagent_type` without the
`requirements-framework:` prefix (`code-reviewer`, `silent-failure-hunter`, …), so each agent gets its own file.

**Teammates to spawn** (all in a SINGLE message for parallel execution):

1. `subagent_type`: "requirements-framework:code-reviewer", `name`: "code-reviewer"
2. `subagent_type`: "requirements-framework:silent-failure-hunter", `name`: "error-auditor"
3. `subagent_type`: "requirements-framework:test-analyzer", `name`: "test-analyzer"
4. `subagent_type`: "requirements-framework:backward-compatibility-checker", `name`: "compat-checker"
5. `subagent_type`: "requirements-framework:type-design-analyzer", `name`: "type-analyzer"
6. `subagent_type`: "requirements-framework:comment-analyzer", `name`: "comment-analyzer"
7. `subagent_type`: "requirements-framework:codex-review-agent", `name`: "codex-reviewer" — ONLY if HAS_CODEX is true
8. `subagent_type`: "requirements-framework:frontend-reviewer", `name`: "frontend-reviewer" — ONLY if HAS_FRONTEND is true
9. `subagent_type`: "requirements-framework:tenant-isolation-auditor", `name`: "tenant-auditor"
10. `subagent_type`: "requirements-framework:appsec-auditor", `name`: "appsec-auditor"
11. `subagent_type`: "requirements-framework:compliance-auditor", `name`: "compliance-auditor"

Each teammate prompt must include the diff context: "Review the following changed files: [file list from scope]"

### Step 6: Wait for Review Tasks

Wait until every teammate you spawned has reported. A teammate has reported when its report message
arrives, when its report file exists, or when it finishes without either:
- Keep your own list of the teammates you spawned and tick each one off as it reports
- Teammates will send findings via automatic message delivery
- A teammate cannot mark its own task complete (no subagent gets TaskUpdate). If you created tasks
  on a shared task list, mark its task complete yourself with TaskUpdate when it reports. Without a
  task list there is nothing to close: the report is the completion signal
- Allow up to 120 seconds per teammate

If a teammate fails to complete within timeout:
- Note the gap in the final report
- Proceed with available findings (fail-open)

### Step 7: Cross-Validation Phase (Lead)

Read every teammate's findings from its report file in `<REVIEW_DIR>/agents/` (the message only carries the
path, counts and verdict). If a file is missing, ask that teammate for its report and write the reply there
yourself. Apply these **domain-specific cross-validation rules** (see ADR-013):

**Location matching**: Same file within 10-line proximity = "same location".

**Cross-Validation Rules**:

| Rule | Agents | Condition | Action |
|------|--------|-----------|--------|
| Error handling quality | code-reviewer + silent-failure-hunter | Both flag same region | Escalate to CRITICAL |
| Error handling specialist | code-reviewer vs silent-failure-hunter | Only sfh flags | Trust specialist (keep sfh severity) |
| Documentation drift | code-reviewer + comment-analyzer | Code change + comment issue same location | Corroborate with note |
| Untested bugs | test-analyzer + code-reviewer | Bug + no tests for same function | Escalate both to CRITICAL |
| Type safety breaks | type-design-analyzer + backward-compat | Weak types + breaking change | Escalate to CRITICAL |
| Type + error paths | type-design-analyzer + silent-failure-hunter | Unenforced invariants + error path | Escalate |
| Suppressed breaks | silent-failure-hunter + backward-compat | Breaking change + silent suppression | Escalate to CRITICAL |
| AI corroboration | codex-review-agent + any | Same location | Corroborate with "confirmed by external AI" |
| AI unique finding | codex-review-agent alone | Unique finding | Keep standalone with "verify manually" note |
| Untested components | frontend-reviewer + test-analyzer | Component issue + no component tests | Escalate both to CRITICAL |
| Frontend + error handling | frontend-reviewer + silent-failure-hunter | a11y/error boundary gap in same region | Escalate to CRITICAL |
| Frontend + code quality | frontend-reviewer + code-reviewer | Both flag same component region | Corroborate with note |
| Frontend + types | frontend-reviewer + type-design-analyzer | Props type issue + component issue | Corroborate |
| Frontend + breaking changes | frontend-reviewer + backward-compat | Breaking prop change + component | Escalate to CRITICAL |
| Security + code quality | appsec-auditor + code-reviewer | Same region flagged | Escalate to CRITICAL |
| Tenant + error handling | tenant-isolation-auditor + silent-failure-hunter | Tenant boundary + silent failure | Escalate to CRITICAL |
| Security + tenant isolation | appsec-auditor + tenant-isolation-auditor | Auth bypass + tenant boundary | Escalate to CRITICAL |
| Compliance + security | compliance-auditor + appsec-auditor | PII exposure + security vuln | Escalate to CRITICAL |
| Compliance + error handling | compliance-auditor + silent-failure-hunter | Audit gap + silent failure | Escalate to CRITICAL |
| Compliance + code quality | compliance-auditor + code-reviewer | Same region flagged | Corroborate with note |
| Tenant + types | tenant-isolation-auditor + type-design-analyzer | Weak tenant type + isolation issue | Escalate to CRITICAL |
| Security AI corroboration | appsec-auditor + codex-review-agent | Same location | Corroborate with "confirmed by external AI" |
| Untested security | appsec-auditor + test-analyzer | Security-critical code + no tests | Escalate to CRITICAL |
| Untested tenant isolation | tenant-isolation-auditor + test-analyzer | Tenant boundary + no tests | Escalate to CRITICAL |

After applying rules:
1. **Deduplicate**: Merge findings about the same location
2. **Group**: Organize by file and severity (CRITICAL first)
3. **Note corroborations**: Mark which agents confirmed each finding

### Step 8: Aggregate and Verdict

Count findings across all sources:
- **CRITICAL_COUNT** = number of CRITICAL issues
- **IMPORTANT_COUNT** = number of IMPORTANT issues
- **SUGGESTION_COUNT** = number of SUGGESTION issues

Provide ONE verdict:

If CRITICAL_COUNT > 0:
  **Verdict**: "FIX ISSUES FIRST"
  - List all critical issues with corroboration status

Else if IMPORTANT_COUNT > 5:
  **Verdict**: "REVIEW RECOMMENDED"
  - Summarize important issues

Else:
  **Verdict**: "READY"
  - Code meets quality standards

Write the report in the Output Format below to `<REVIEW_DIR>/RAPPORT.md` (a re-review adds a dated section at
the top, see Step 1b), then print it and the path.

### Step 9: Cleanup

1. Send shutdown_request to all remaining teammates via SendMessage
2. Wait briefly for shutdown responses
3. If you created a team with TeamCreate, use TeamDelete to clean up team resources; without one there is nothing to delete

## Output Format

```markdown
# Deep Review — Cross-Validated Report

## Scope
[Files reviewed]

## Team
- code-reviewer: [status]
- silent-failure-hunter: [status]
- test-analyzer: [status]
- backward-compatibility-checker: [status]
- type-design-analyzer: [status]
- comment-analyzer: [status]
- codex-review-agent: [status or "skipped (CLI not available)"]
- frontend-reviewer: [status or "skipped (no frontend files)"]
- tenant-isolation-auditor: [status]
- appsec-auditor: [status]
- compliance-auditor: [status]

## Corroborated Findings (confirmed by cross-validation rules)
### CRITICAL: [title] — [rule name]
- **Agents**: [agent1] + [agent2]
- **Location**: `file:line`
- **Description**: What was found and which cross-validation rule applied
- **Fix**: Combined recommendation

## Individual Findings
### CRITICAL: [title] — [agent name]
- **Location**: `file:line`
- **Description**: [finding]
- **Fix**: [recommendation]

### IMPORTANT: [title] — [agent name]
- **Location**: `file:line`
- **Description**: [finding]
- **Fix**: [recommendation]

### SUGGESTION: [title] — [agent name]
- **Location**: `file:line`
- **Description**: [finding]
- **Fix**: [recommendation]

## Summary
- **CRITICAL**: X (Y corroborated)
- **IMPORTANT**: X
- **SUGGESTION**: X
- **Verdict**: READY | REVIEW RECOMMENDED | FIX ISSUES FIRST
```

## Usage

```bash
/requirements-framework:deep-review
```
