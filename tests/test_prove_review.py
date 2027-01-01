#!/usr/bin/env python3
"""Tests for hooks/lib/prove_review — the reviewer that proves bugs with tests.

Every model call is faked; git and the proof commands are real, in temp repos.

Run: uv run python tests/test_prove_review.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "hooks" / "lib"))

from prove_review import claude_cli, cli, merging, proof, report, stages, workspace  # noqa: E402
from prove_review.models import (  # noqa: E402
    Finding, ModelReply, ProofAttempt, ReviewResult, Status,
)
from prove_review.pipeline import ReviewPipeline  # noqa: E402

BAD = "def half(n):\n    return n // 3\n"
GOOD = "def half(n):\n    return n // 2\n"
TEST = "from calc import half\nassert half(4) == 2\n"
FIX = (
    "--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n"
    " def half(n):\n-    return n // 3\n+    return n // 2\n"
)


class TestRunner:
    __test__ = False

    def __init__(self):
        self.passed, self.failed = 0, []

    def test(self, name, condition, msg=""):
        if condition:
            self.passed += 1
            print(f"  ✓ {name}")
        else:
            self.failed.append((name, msg))
            print(f"  ✗ {name}: {msg}")

    def summary(self):
        print(f"\n{self.passed}/{self.passed + len(self.failed)} passed")
        return 1 if self.failed else 0


def git(repo, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


def make_repo(root, base=GOOD, head=BAD):
    repo = Path(root) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "calc.py").write_text(base)
    git(repo, "add", "."), git(repo, "commit", "-qm", "base")
    (repo / "calc.py").write_text(head)
    git(repo, "commit", "-qam", "change half")
    return repo


def finding(**over):
    return Finding(**{**dict(file="calc.py", line=2, title="half divides by three",
                             body="half(4) returns 1", kind="bug", confidence=0.9,
                             found_by=("logic",)), **over})


class FakeModel:
    """Answers by request label, so stages can be driven without a model."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def run(self, request):
        self.calls.append(request)
        answer = self.answers[request.label.split(":")[0]]
        data = answer(request) if callable(answer) else answer
        return ModelReply(data=data, cost_usd=0.5)


def attempt_writer(test=TEST, command="python3 test_half.py", verdict="bug", fix=True):
    """A proof author that leaves its test and fix in the checkout it was given."""
    def write(request):
        cwd = Path(request.cwd)
        (cwd / "test_half.py").write_text(test)
        if fix:
            (cwd / "calc.py").write_text(GOOD)
        return {"verdict": verdict, "reason": "checked", "test_files": ["test_half.py"],
                "test_command": command}
    return write


def test_workspace(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        target = workspace.resolve_target(repo, "HEAD~1..HEAD", default_base="main")
        r.test("range resolves to two shas", len(target.base_sha) == len(target.head_sha) == 40)
        diff = workspace.read_diff(target)
        r.test("diff holds the change", "+    return n // 3" in diff)
        before = git(repo, "status", "--porcelain")
        with workspace.checkout(target.repo, target.head_sha) as path:
            r.test("checkout has the head content", (path / "calc.py").read_text() == BAD)
            r.test("checkout has no remote to fetch a fix from",
                   git(path, "remote") == "")
        r.test("checkout is removed", not path.exists())
        r.test("the user's repo is untouched", git(repo, "status", "--porcelain") == before)

        (repo / "new.py").write_text("x = 1\n")
        (repo / "calc.py").write_text("def half(n):\n    return 0\n")
        dirty = workspace.resolve_target(repo, "", default_base="main")
        text = workspace.read_diff(dirty)
        r.test("no argument reviews uncommitted work, new files too",
               "return 0" in text and "new.py" in text)
        r.test("and leaves the index alone", "?? new.py" in git(repo, "status", "--porcelain"))
        try:
            workspace.resolve_target(repo, "no-such-branch", default_base="main")
            r.test("unknown ref raises", False)
        except workspace.TargetError:
            r.test("unknown ref raises", True)


def test_dependency_links(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        (repo / "node_modules").mkdir()
        (repo / "node_modules" / "x.js").write_text("")
        with workspace.checkout(repo, git(repo, "rev-parse", "HEAD")) as path:
            r.test("installed dependencies are available to the proof",
                   (path / "node_modules" / "x.js").exists())
            r.test("but are not part of the fix diff", git(path, "status", "--porcelain") == "")


def test_split_diff(r):
    one = "diff --git a/a b/a\n" + "+x\n" * 50
    two = "diff --git a/b b/b\n" + "+y\n" * 50
    r.test("small diff stays whole", stages.split_diff(one + two, 10_000) == [one + two])
    parts = stages.split_diff(one + two, len(one) + 5)
    r.test("large diff splits between files", parts == [one, two], str(len(parts)))
    r.test("nothing is lost", "".join(parts) == one + two)


def test_merging(r):
    items = [finding(), finding(line=3, found_by=("contract",), confidence=0.7),
             finding(file="b.py", title="other")]
    merged = merging.apply_groups(items, [[0, 1], [2]])
    r.test("groups become one finding each", len(merged) == 2)
    r.test("the most confident wording wins", merged[0].line == 2)
    r.test("all finders are credited", merged[0].found_by == ("logic", "contract"))
    r.test("a forgotten finding is kept", len(merging.apply_groups(items, [[0, 1]])) == 2)
    r.test("bad indices are ignored", len(merging.apply_groups(items, [[0, 99], [1, 0]])) == 3)


def test_proof_check(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        head, base = git(repo, "rev-parse", "HEAD"), git(repo, "rev-parse", "HEAD~1")
        good = ProofAttempt({"test_half.py": TEST}, "python3 test_half.py", FIX)
        with workspace.checkout(repo, head) as path:
            _proof_cases(r, path, head, base, good)


def _proof_cases(r, path, head, base, good):
    checker = proof.ProofChecker(path, head, base, timeout_s=30)

    res = checker.check(good)
    r.test("fails on bad, passes on fix: valid", res.valid, str(res))
    r.test("passes on the old code: a regression", res.regression)

    always_fails = ProofAttempt({"test_half.py": "assert False"}, good.command, FIX)
    r.test("a test that also fails on the fix is no proof",
           not checker.check(always_fails).valid)
    never_fails = ProofAttempt({"test_half.py": "pass"}, good.command, FIX)
    r.test("a test that passes on the bad code is no proof",
           not checker.check(never_fails).valid)
    no_fix = ProofAttempt({"test_half.py": TEST}, good.command, "")
    r.test("no fix, no proof", not checker.check(no_fix).valid)
    escape = ProofAttempt({"../evil.py": TEST}, good.command, FIX)
    r.test("a test outside the checkout is refused", not checker.check(escape).valid)
    r.test("and not written", not (path.parent / "evil.py").exists())
    slow = ProofAttempt({"test_half.py": "import time; time.sleep(9)"}, good.command, FIX)
    quick = proof.ProofChecker(path, head, base, timeout_s=1)
    r.test("a hanging test is no proof", not quick.check(slow).valid)


def test_secrets_stay_out(r):
    env = proof.test_environment({"PATH": "/bin", "GITHUB_TOKEN": "a", "OPENAI_API_KEY": "b",
                                  "DB_PASSWORD": "c", "HOME": "/h"})
    r.test("tests run without secrets", set(env) == {"PATH", "HOME"}, str(env))


def run_pipeline(repo, answers, **options):
    target = workspace.resolve_target(repo, "HEAD~1..HEAD", default_base="main")
    model = FakeModel(answers)
    return ReviewPipeline(model, **options).review(target), model


def raw(f):
    return {"file": f.file, "line": f.line, "title": f.title, "body": f.body,
            "kind": f.kind, "confidence": f.confidence}


def test_pipeline(r):
    judge_yes = {"real": True, "reason": "contract says half"}
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        answers = {"find": {"findings": [raw(finding())]}, "merge": {"groups": [[0, 1, 2, 3, 4]]},
                   "prove": attempt_writer(), "judge": judge_yes}
        res, model = run_pipeline(repo, answers)
        r.test("a proven bug is reported as proven",
               [f.status for f in res.findings] == [Status.PROVEN], str(res))
        r.test("with its test, command and fix",
               res.findings[0].proof.command == "python3 test_half.py"
               and "n // 2" in res.findings[0].proof.fix_patch
               and "test_half.py" not in res.findings[0].proof.fix_patch)
        r.test("cost adds up", abs(res.cost_usd - 0.5 * len(model.calls)) < 1e-9)
        finders = [c for c in model.calls if c.label.startswith("find")]
        r.test("finders cannot run commands or write",
               all(set(c.tools) == {"Read", "Grep", "Glob"} for c in finders))

        res, _ = run_pipeline(repo, {**answers, "judge": {"real": False, "reason": "intended"}})
        r.test("the judge can reject a test that asserts the wrong thing",
               not res.findings and len(res.rejected) == 1)

        res, _ = run_pipeline(repo, {**answers, "prove": attempt_writer(verdict="not_a_bug")})
        r.test("a refuted finding is dropped", not res.findings and len(res.rejected) == 1)

        res, _ = run_pipeline(repo, {**answers, "prove": attempt_writer(test="assert False")})
        r.test("an author's claim is not enough: the engine reruns the test",
               [f.status for f in res.findings] == [Status.UNPROVEN])

        note = finding(kind="note", title="comment is wrong")
        res, model = run_pipeline(repo, {**answers, "find": {"findings": [raw(note)]}})
        r.test("what no test can show is listed apart",
               [f.status for f in res.findings] == [Status.NOTE])
        r.test("and is not sent to the prover",
               not any(c.label.startswith("prove") for c in model.calls))

        res, model = run_pipeline(repo, {**answers, "find": {"findings": []}})
        r.test("a clean change gives no findings, and no more calls",
               not res.findings and all(c.label.startswith("find") for c in model.calls))


def test_pipeline_failures(r):
    def broken(_request):
        raise claude_cli.ModelError("down")

    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        answers = {"find": {"findings": [raw(finding())]}, "merge": broken,
                   "prove": broken, "judge": {"real": True, "reason": ""}}
        res, _ = run_pipeline(repo, answers)
        r.test("a failed prover leaves the finding unproven, not lost",
               res.findings and all(f.status is Status.UNPROVEN for f in res.findings))
        r.test("and the failure is reported", any("down" in e for e in res.errors), str(res.errors))
        try:
            run_pipeline(repo, {**answers, "find": broken})
            r.test("all finders failing is an error, never 'no bugs'", False)
        except claude_cli.ModelError:
            r.test("all finders failing is an error, never 'no bugs'", True)
        res, _ = run_pipeline(repo, {**answers, "merge": {"groups": []}}, max_usd=1.0)
        r.test("a spent budget stops new work and says so",
               any("budget" in e for e in res.errors), str(res.errors))


def test_claude_cli(r):
    request = claude_cli.ModelRequest(label="find:x", prompt="p", system="s", schema={"a": 1},
                                      tools=("Read",), cwd="/tmp", model="opus")
    cmd = claude_cli.build_command(request)
    r.test("user hooks and MCP servers stay out of nested calls",
           cmd[cmd.index("--setting-sources") + 1] == "" and "--strict-mcp-config" in cmd)
    ok = json.dumps({"is_error": False, "structured_output": {"a": 2}, "total_cost_usd": 0.1})
    r.test("reply is parsed", claude_cli.parse_reply(ok).data == {"a": 2})
    r.test("text before the json is skipped", claude_cli.parse_reply("warn\n" + ok).cost_usd == 0.1)
    for bad in ("", "nonsense", json.dumps({"is_error": True, "result": "limit"}),
                json.dumps({"is_error": False, "result": "no structure"})):
        try:
            claude_cli.parse_reply(bad)
            r.test(f"bad reply raises: {bad[:20]!r}", False)
        except claude_cli.ModelError:
            r.test(f"bad reply raises: {bad[:20]!r}", True)


def test_report(r):
    proven = finding(status=Status.PROVEN,
                     proof=ProofAttempt({"t.py": TEST}, "python3 t.py", FIX))
    res = ReviewResult(base_sha="a" * 40, head_sha="b" * 40,
                       findings=[proven, finding(status=Status.NOTE, title="stale comment")],
                       rejected=[finding(title="nope", reason="intended")], cost_usd=1.5,
                       seconds=60, errors=["merge: down"])
    text = report.to_markdown(res)
    r.test("proven comes before notes",
           text.index("half divides by three") < text.index("stale comment"))
    r.test("the command to rerun is shown", "python3 t.py" in text)
    r.test("cost and problems are shown", "$1.50" in text and "merge: down" in text)
    data = json.loads(report.to_json(res))
    r.test("json carries the proof", data["findings"][0]["proof"]["command"] == "python3 t.py")
    r.test("json status is plain text", data["findings"][0]["status"] == "proven")
    with tempfile.TemporaryDirectory() as tmp:
        report.write(res, Path(tmp))
        r.test("tests and fixes are saved for the user",
               (Path(tmp) / "proofs" / "1" / "t.py").read_text() == TEST
               and (Path(tmp) / "proofs" / "1" / "fix.patch").read_text() == FIX)


def test_cli(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        out = Path(tmp) / "out"
        model = FakeModel({"find": {"findings": []}})
        rc = cli.main(["--repo", str(repo), "--base", "HEAD~1", "--head", "HEAD",
                       "--json", str(Path(tmp) / "o.json"), "--out-dir", str(out)], model=model)
        r.test("cli succeeds and writes json", rc == 0 and
               json.loads((Path(tmp) / "o.json").read_text())["findings"] == [])
        r.test("and the report", (out / "RAPPORT.md").exists())
        r.test("nothing to review is not an error",
               cli.main(["--repo", str(repo), "HEAD..HEAD"], model=model) == 0)
        r.test("a bad ref exits 2", cli.main(["--repo", str(repo), "nope"], model=model) == 2)


def main():
    r = TestRunner()
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            print(f"\n{name}")
            test(r)
    return r.summary()


if __name__ == "__main__":
    sys.exit(main())
