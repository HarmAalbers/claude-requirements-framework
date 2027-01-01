#!/usr/bin/env python3
"""Tests for hooks/lib/prove_review — the reviewer that proves bugs with tests.

Every model call is faked; git and the proof commands are real, in temp repos.

Run: uv run python tests/test_prove_review.py
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "hooks" / "lib"))

from prove_review import claude_cli, cli, merging, pipeline, processes, proof, report, stages, workspace  # noqa: E402
from prove_review.models import (  # noqa: E402
    Finding, ModelReply, ProofAttempt, ReviewResult, Status,
)
from prove_review.pipeline import ReviewPipeline  # noqa: E402
from prove_review.prompts import LENSES  # noqa: E402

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
                "test_command": command, "setup_command": "pip install x"}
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


def test_scope_forms(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        git(repo, "checkout", "-q", "-b", "side", "HEAD~1")
        (repo / "side.py").write_text("s = 1\n")
        git(repo, "add", "."), git(repo, "commit", "-qm", "side")
        three = workspace.resolve_target(repo, "main...side", default_base="main")
        r.test("a...b starts at the merge base", "half" not in workspace.read_diff(three))
        git(repo, "update-ref", "refs/pull/7/head", "side")
        git(repo, "remote", "add", "origin", str(repo))
        pr = workspace.resolve_target(repo, "#7", default_base="main")
        r.test("#7 means pull request 7", pr.head_sha == git(repo, "rev-parse", "side"))


def test_shallow_clone(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        shallow = Path(tmp) / "shallow"
        git(Path(tmp), "clone", "-q", "--depth", "1", f"file://{repo}", str(shallow))
        (shallow / "calc.py").write_text("x = 1\n")
        target = workspace.resolve_target(shallow, "", default_base="HEAD")
        with workspace.checkout(target.repo, target.head_sha) as path:
            r.test("uncommitted work in a shallow clone can be checked out",
                   (path / "calc.py").read_text() == "x = 1\n")


def test_fix_patches(r):
    """A fix must survive the trip from the author's checkout into a clean one."""
    def patch_for(repo, edit):
        head = git(repo, "rev-parse", "HEAD")
        with workspace.checkout(repo, head) as path:
            (path / "test_half.py").write_text(TEST)
            edit(path)
            attempt = proof.read_attempt(path, ["test_half.py"], "python3 test_half.py")
            return attempt, proof.ProofChecker(path, head, head, timeout_s=30).check(attempt)

    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)

        def with_new_file(path):
            (path / "helper.py").write_text("def half(n):\n    return n // 2\n")
            (path / "calc.py").write_text("from helper import half  # noqa\n")
        attempt, check = patch_for(repo, with_new_file)
        r.test("a fix may add a file", "helper.py" in attempt.fix_patch and check.valid, str(check))

        git(repo, "config", "diff.noprefix", "true")
        os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="diff.noprefix",
                          GIT_CONFIG_VALUE_0="true")
        try:
            _, check = patch_for(repo, lambda p: (p / "calc.py").write_text(GOOD))
        finally:
            for key in ("GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
                del os.environ[key]
        r.test("the user's diff settings do not break the patch", check.valid, str(check))

    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp, base="x = 1\n", head="x = 2\n")
        (repo / "calc.py").write_bytes(BAD.replace("\n", "\r\n").encode())
        git(repo, "commit", "-qam", "crlf")
        _, check = patch_for(
            repo, lambda p: (p / "calc.py").write_bytes(GOOD.replace("\n", "\r\n").encode()))
        r.test("files with Windows line endings can be fixed", check.valid, str(check))


def test_processes(r):
    started = time.monotonic()
    done = processes.run(["bash", "-c", "setsid sleep 20 & sleep 20"], Path("/tmp"), {}, 1)
    r.test("a stuck command stops at its time limit, whatever it left behind",
           done.timed_out and time.monotonic() - started < 5)
    with tempfile.TemporaryDirectory() as tmp:
        processes.run(["bash", "-c", "(sleep 1; touch late) & echo hi"], Path(tmp),
                      {"PATH": os.environ["PATH"]}, 5)
        time.sleep(1.5)
        r.test("background work ends with its command", not (Path(tmp) / "late").exists())


def test_dependencies(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        (repo / "node_modules").mkdir()
        (repo / "node_modules" / "x.js").write_text("")
        editable = repo / ".venv" / "lib" / "site-packages" / "app.pth"
        editable.parent.mkdir(parents=True)
        editable.write_text(f"{repo}/src\n")
        with workspace.checkout(repo, git(repo, "rev-parse", "HEAD")) as path:
            r.test("installed dependencies are available to the proof",
                   (path / "node_modules" / "x.js").exists())
            (path / "node_modules" / "new.js").write_text("")
            r.test("installing in the checkout leaves the user's packages alone",
                   not (repo / "node_modules" / "new.js").exists())
            link = (path / ".venv" / "lib" / "site-packages" / "app.pth").read_text()
            r.test("an editable install points at the checkout, not at the user's files",
                   link.strip() == str(path / "src"), link)
            r.test("and the user's own install still points home",
                   editable.read_text() == f"{repo}/src\n")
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
    note = finding(kind="note", confidence=0.99)
    r.test("a bug stays a bug when merged with a note",
           merging.apply_groups([finding(), note], [[0, 1]])[0].kind == "bug")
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
    bad_patch = ProofAttempt(good.test_files, good.command, FIX.replace("n // 3", "n // 9"))
    r.test("a fix that does not apply is no proof, and says so",
           "apply" in checker.check(bad_patch).detail)
    slow = ProofAttempt({"test_half.py": "import time; time.sleep(9)"}, good.command, FIX)
    quick = proof.ProofChecker(path, head, base, timeout_s=1)
    r.test("a hanging test is no proof", not quick.check(slow).valid)


def test_temp_files(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        with workspace.checkout(repo, git(repo, "rev-parse", "HEAD")) as path:
            scratch = Path(processes.user_environment(os.environ, path)["TMPDIR"])
            (scratch / "junk").write_text("")
            r.test("temp files of reviewed code stay outside the code", path not in scratch.parents)
        r.test("and go when the checkout goes", not scratch.exists())


def test_checkout_pool(r):
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_repo(tmp)
        (repo / ".gitignore").write_text("built/\n")
        git(repo, "add", "."), git(repo, "commit", "-qm", "ignore builds")
        head = workspace.git(repo, "rev-parse", "HEAD").strip()
        with workspace.CheckoutPool(repo, head) as pool:
            with pool.lend() as first:
                (first / "calc.py").write_text("edited")
                (first / "stray.py").write_text("x")
                (first / "built").mkdir()
                (first / "built" / "lib").write_text("slow to build")
                workspace.git(first, "checkout", "--quiet", "--force", "--detach", "HEAD~1")
                with pool.lend() as second:
                    r.test("checkouts in use at the same time are separate", first != second)
            with pool.lend() as again:
                r.test("a returned checkout is used again", again in (first, second))
                with pool.lend() as other:
                    used = first if first in (again, other) else None
                    r.test("with every edit undone and the reviewed commit back",
                           used is not None and (used / "calc.py").read_text() == BAD
                           and not (used / "stray.py").exists()
                           and workspace.git(used, "rev-parse", "HEAD").strip() == head)
                    r.test("and installed or built files kept", (first / "built" / "lib").exists())
        r.test("the pool removes its checkouts", not first.exists() and not second.exists())


def test_proofs_at_once(r):
    r.test("proofs leave half the cores free, and number at most five",
           [pipeline.proofs_at_once(n) for n in (None, 1, 4, 10, 64)] == [1, 1, 2, 5, 5])


def test_secrets_stay_out(r):
    env = processes.user_environment({"PATH": "/bin", "GITHUB_TOKEN": "a", "OPENAI_API_KEY": "b",
                                  "DB_PASSWORD": "c", "HOME": "/h"})
    r.test("tests run without secrets", set(env) == {"PATH", "HOME"}, str(env))
    env = processes.user_environment({"PATH": "/uv:/bin", "PROVE_REVIEW_PATH": "/bin",
                                      "VIRTUAL_ENV": "/uv"})
    r.test("tests see the user's own PATH, not the engine's", env == {"PATH": "/bin"}, str(env))
    env = claude_cli.claude_environment({"PATH": "/bin", "ANTHROPIC_API_KEY": "k",
                                         "GITHUB_TOKEN": "g", "AWS_SECRET_ACCESS_KEY": "a"})
    r.test("claude keeps its login and nothing else", set(env) == {"PATH", "ANTHROPIC_API_KEY"})
    env = claude_cli.claude_environment({"CLAUDE_CODE_USE_BEDROCK": "1",
                                         "AWS_SECRET_ACCESS_KEY": "a"})
    r.test("on Bedrock the login is the AWS one", "AWS_SECRET_ACCESS_KEY" in env)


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
        answers = {"find": {"findings": [raw(finding())]}, "merge": {"groups": [list(range(len(LENSES)))]},
                   "prove": attempt_writer(), "judge": judge_yes}
        res, model = run_pipeline(repo, answers)
        r.test("a proven bug is reported as proven",
               [f.status for f in res.findings] == [Status.PROVEN], str(res))
        r.test("with its test, command and fix",
               res.findings[0].proof.command == "python3 test_half.py"
               and "n // 2" in res.findings[0].proof.fix_patch
               and "test_half.py" not in res.findings[0].proof.fix_patch)
        r.test("and how to install what the test needs",
               res.findings[0].proof.setup == "pip install x")
        several = {"findings": [{**raw(finding()), "line": n} for n in range(1, 7)]}
        res, model = run_pipeline(repo, {**answers, "find": several,
                                         "merge": {"groups": [list(range(n, 6 * len(LENSES), 6))
                                                              for n in range(6)]}})
        provers = [c.cwd for c in model.calls if c.label.startswith("prove")]
        r.test("proofs share a few checkouts instead of each making its own",
               len(provers) == 6 and len(set(provers)) <= pipeline.proofs_at_once(os.cpu_count()),
               str(provers))
        r.test("and sharing does not spoil a proof",
               [f.status for f in res.findings] == [Status.PROVEN] * 6, str(res))
        named = lambda f: lambda req: {"findings": [{**raw(finding()), "file": f(req.cwd)}]}  # noqa: E731
        absolute, _ = run_pipeline(repo, {**answers, "find": named(lambda cwd: f"{cwd}/calc.py")})
        r.test("a path into the throwaway checkout is reported relative to the repository",
               [f.file for f in absolute.findings] == ["calc.py"], str(absolute))
        outside, _ = run_pipeline(repo, {**answers, "find": named(lambda _cwd: "/etc/hosts")})
        r.test("any other path is left as it is",
               [f.file for f in outside.findings] == ["/etc/hosts"], str(outside))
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
        r.test("and says what went wrong with the proof",
               "fails on the fix" in res.findings[0].proof_problem)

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
        res, _ = run_pipeline(repo, {**answers, "merge": {"groups": [list(range(len(LENSES)))]},
                                     "prove": attempt_writer(), "judge": broken})
        r.test("what the judge never saw is not reported as a finding", not res.findings, str(res))
        r.test("but is kept apart, with its proof",
               [f.status for f in res.unchecked] == [Status.UNCHECKED] and res.unchecked[0].proof,
               str(res.unchecked))
        note = {"findings": [{**raw(finding(kind="note")), "extra": 1}]}
        res, _ = run_pipeline(repo, {**answers, "find": note, "judge": broken})
        r.test("the same holds for a note, and unknown fields are ignored",
               res.unchecked and not res.findings, str(res))

        def costly(_request):
            raise claude_cli.ModelError("limit", cost_usd=3.0)
        res, _ = run_pipeline(repo, {**answers, "prove": costly})
        r.test("failed calls count in the cost", res.cost_usd >= 15, str(res.cost_usd))
        res, _ = run_pipeline(repo, {**answers, "merge": {"groups": []}}, max_usd=1.0)
        r.test("a spent budget stops new work and says so",
               any("budget" in e for e in res.errors), str(res.errors))
        r.test("and leaves the rest unchecked instead of reporting it",
               res.unchecked and not res.findings, str(res))
        doubts = {"findings": [{**raw(finding()), "line": n, "confidence": c}
                               for n, c in ((1, 0.3), (2, 0.9), (3, 0.6))]}
        groups = [list(range(n, 3 * len(LENSES), 3)) for n in range(3)]
        seen = []
        def note_order(request):
            seen.append(float(request.label.rsplit(" ", 1)[1]))
            return {"real": True, "reason": ""}
        doubts["findings"] = [{**f, "kind": "note", "title": f"sure {f['confidence']}"}
                              for f in doubts["findings"]]
        cores, pipeline.os.cpu_count = pipeline.os.cpu_count, lambda: 1
        try:
            run_pipeline(repo, {**answers, "find": doubts, "merge": {"groups": groups},
                                "judge": note_order})
        finally:
            pipeline.os.cpu_count = cores
        r.test("the surest candidates are checked first, so a budget goes to them",
               seen == [0.9, 0.6, 0.3], str(seen))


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
                     proof=ProofAttempt({"t.py": TEST}, "python3 t.py", FIX, "npm ci"))
    res = ReviewResult(base_sha="a" * 40, head_sha="b" * 40,
                       findings=[proven, finding(status=Status.NOTE, title="stale comment")],
                       rejected=[finding(title="nope", reason="intended")], cost_usd=1.5,
                       seconds=60, errors=["merge: down"])
    text = report.to_markdown(res)
    r.test("proven comes before notes",
           text.index("half divides by three") < text.index("stale comment"))
    r.test("the command to rerun is shown, after its setup",
           text.index("npm ci") < text.index("python3 t.py"))
    r.test("cost and problems are shown", "$1.50" in text and "merge: down" in text)
    data = json.loads(report.to_json(res))
    r.test("json carries the proof", data["findings"][0]["proof"]["command"] == "python3 t.py")
    r.test("json status is plain text", data["findings"][0]["status"] == "proven")
    with tempfile.TemporaryDirectory() as tmp:
        report.write(res, Path(tmp))
        r.test("tests and fixes are saved for the user",
               (Path(tmp) / "proofs" / "1" / "t.py").read_text() == TEST
               and (Path(tmp) / "proofs" / "1" / "fix.patch").read_text() == FIX)
        res.findings = []
        report.write(res, Path(tmp))
        r.test("a second review clears the proofs of the first",
               not (Path(tmp) / "proofs").exists())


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
        outage = FakeModel({"find": {"findings": [raw(finding())]}, "merge": {"groups": []}})
        def limited(_request):
            raise claude_cli.ModelError("You've hit your 5-hour limit")
        outage.answers.update(prove=limited, judge=limited)
        rc = cli.main(["--repo", str(repo), "HEAD~1..HEAD", "--out-dir", str(out)], model=outage)
        text = (out / "RAPPORT.md").read_text()
        r.test("a review cut off by an outage exits 3 and says so first",
               rc == 3 and text.index("incomplete") < text.index("half divides"), text[:300])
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
