---
name: prove-review
description: "Find the bugs in a change and prove each one with a test that fails on it and passes on a fix"
argument-hint: "[branch | a..b | PR#]"
allowed-tools: ["Bash", "Read"]
---

> **Workflow position**: an alternative to `/deep-review` that hunts bugs only. Both satisfy `pr_reviewed`.

# `/prove-review` — Bugs With Proof

Six reviewers read the change from different angles. For each bug they report, a separate agent writes
a test and a fix in a throwaway checkout; the script then reruns both itself, and a judge checks that the
test asserts what the project intends. Your working tree is not touched. See ADR-026.

The review runs the project's tests and code. Use it only on changes you would run yourself.

## Where the report goes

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

Here `<name>` is `prove-review`. The reviewers run inside the script, not as prompted agents, so there are
no `agents/` files.

## Run

It can take more than ten minutes, so start it with `run_in_background: true` and wait for it to finish:

```bash
mkdir -p "<REVIEW_DIR>"
${CLAUDE_PLUGIN_ROOT}/scripts/prove-review "$ARGUMENTS" --out-dir "<REVIEW_DIR>"
```

For a re-review, first move the existing `RAPPORT.md` content below the new output instead of overwriting it.

- On exit 3 the review is incomplete: relay the report, say so first, and offer to run it again.
- On any other non-zero exit, show the error and **STOP**. Do not review the change yourself instead.
- Otherwise relay the printed report as it is. Do not add, drop or reword findings.
- Then name the folder with the tests and fixes (`<REVIEW_DIR>/proofs/`) and offer to add the tests to the
  project and apply the fixes. Change nothing before the user agrees.
