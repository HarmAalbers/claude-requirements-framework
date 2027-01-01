# ADR-026: A reviewer that proves its bugs

**Status**: Accepted (2027-01-01)

## Context

`/deep-review` (ADR-012) raises severity when two agents agree (ADR-013). Those agents share one model, so
they can share a mistake, and the rule was never checked against real bugs. Measured elsewhere, finding
bugs is the easier half: separating real ones from plausible ones is where reviewers fail.

## Decision

`/prove-review` settles each reported bug by experiment instead of by vote:

1. **Find.** Six read-only reviewers read the diff from different angles. On development cases three of five
   hard bugs were seen by one reviewer only, so agreement between them is not used as evidence.
2. **Merge.** Reports of one defect become one finding.
3. **Prove.** An agent writes a test and a minimal fix in a throwaway checkout. A few checkouts are
   shared: each is reset before reuse, which undoes edits but keeps installed packages and builds.
4. **Check.** The engine resets the checkout and runs the test itself: it must fail on the change, twice,
   and pass with the fix. It also runs on the old code, which shows whether the bug is a regression.
5. **Judge.** A call that did not write the test decides whether it asserts what the project intends.

Results come in three lists: proven, judged real but unproven, and notes that no test could show.
Candidates are checked surest first. Any that a failure or a spent budget left unjudged are listed
apart and do not count as findings: in the first scored run, 81 of them were reported as likely bugs.

The engine is `hooks/lib/prove_review/`, standard library only. The bundle build copies it into the plugin,
so unlike `/v3-review` (ADR-018) it runs outside this repo. It calls the `claude` CLI, so it uses the
user's own login. Scoring runs the same script as the command.

## Consequences

- It runs the reviewed code. Variables that look like secrets are removed from the test environment, and
  Claude's sandbox is switched on, but that only takes effect where the OS supports it.
- A bug that cannot be tested on the user's machine is at best "likely".
- If every reviewer call fails, the command fails. It never reports that as "no bugs".
- `/deep-review` and `/v3-review` stay until measurements show whether this replaces them.
