"""Command line entry: prove-review [scope]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import report, workspace
from .claude_cli import ClaudeCli, ModelError
from .models import Model
from .pipeline import ReviewPipeline


def _default_base(repo: Path) -> str:
    """The configured review base, falling back to origin/master as the other reviews do."""
    from diff_scope import base_from_config  # sibling module in hooks/lib

    configured = base_from_config(str(repo))
    for ref in (configured, "origin/HEAD", "origin/main", "origin/master", "main", "master"):
        try:
            workspace.git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            return ref
        except workspace.TargetError:
            continue
    return configured


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="prove-review", description=__doc__)
    parser.add_argument("scope", nargs="?", default="",
                        help="branch, a..b or PR number; empty means this branch and uncommitted work")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--base", help="with --head: review exactly this range")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--json", type=Path, help="also write the result as JSON here")
    parser.add_argument("--out-dir", type=Path, help="write report, tests and fixes here")
    parser.add_argument("--max-usd", type=float, help="start no new model calls past this cost")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, model: Model | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    scope = f"{args.base}..{args.head}" if args.base else args.scope.strip()
    try:
        target = workspace.resolve_target(args.repo, scope,
                                          _default_base(workspace.top_level(args.repo)))
        result = ReviewPipeline(model or ClaudeCli(), max_usd=args.max_usd).review(target)
    except (workspace.TargetError, ModelError) as e:
        print(f"prove-review: {e}", file=sys.stderr)
        return 2
    if args.out_dir:
        report.write(result, args.out_dir)
    if args.json:
        args.json.write_text(report.to_json(result))
    print(report.to_markdown(result).encode(errors="replace").decode())
    return 3 if result.incomplete else 0
