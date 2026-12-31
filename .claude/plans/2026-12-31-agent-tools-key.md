# Agent tool lists under `tools`

## Problem

The 24 agents in `plugins/requirements-framework/agents/` declared their tool list under
`allowed-tools`. That is the frontmatter key of commands and skills. Claude Code ignores it on an
agent (debug log: "did you mean tools?"), and an agent without `tools` inherits every tool. So no
list was ever enforced: `refactor-investigator`, read-only by its prompt, was registered with all tools.

## Change

Rename `allowed-tools` to `tools` in every agent template (`*.md.j2`) and its rendering (`*.md`).
The rename enforces the lists for the first time, so the lists that would break under enforcement
are corrected first, while the key is still ignored.

1. `/arch-review` teammates (`adr-guardian`, `tdd-validator`, `solid-reviewer`, `refactor-advisor`,
   `commit-planner`) gain `SendMessage` and `TaskUpdate`: the command tells them to use both.
2. `refactor-investigator` names the context7 tools as the plugin registers them
   (`mcp__plugin_context7_context7__*` instead of `mcp__plugin_context7-plugin_context7__*`).
3. The rename itself, in all 24 agents.

Each step bumps `plugins/requirements-framework/.claude-plugin/plugin.json` (7.4.8, 7.4.9, 7.4.10).

## Left as it is

- `refactor-executor` keeps `Edit`, `Write`, `Bash` without `Read`: its prompt forbids reading files.
- `sentry-triage` keeps no list: it needs the Sentry MCP tools, whose names differ per install.
- Commands and skills keep `allowed-tools`, the right key there.
- The `git_hash` frontmatter key (an unknown-key warning per file) is written by
  `update-plugin-versions.sh` and the CI auto-bump; a separate decision.

## Testing strategy

Test first (red, then green), in `hooks/test_requirements.py`, registered in `main()`:

- `test_agents_declare_tools_under_the_key_claude_code_reads`: for every `agents/*.md` and
  `agents/*.md.j2`, the frontmatter has no `allowed-tools` key. Red before step 3, green after.
- `tests/test_partials.py::test_review_agents_may_write_their_report` reads the `tools:` line
  instead of `allowed-tools:`, so it keeps checking that review agents may `Write` their report.

Not covered by a unit test: that Claude Code enforces the lists and that every agent still has the
tools its prompt uses. That is checked by running `/arch-review` with the dev build.
