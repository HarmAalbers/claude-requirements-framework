#!/usr/bin/env python3
"""
PostToolUse hook for Skill tool - auto-satisfies requirements when skills complete.

This hook runs after a Skill tool completes and checks if the skill
maps to a requirement that should be auto-satisfied. This enables
a seamless workflow where running /requirements-framework:pre-commit automatically
satisfies the pre_commit_review requirement.

Input (stdin):
    JSON with tool completion details:
    {
        "tool_name": "Skill",
        "tool_input": {"skill": "requirements-framework:pre-commit"},
        "session_id": "abc12345"
    }

Output:
    None (logging only)

Environment:
    CLAUDE_PROJECT_DIR: Project directory (defaults to cwd)
"""
import json
import sys
from pathlib import Path

# Add lib to path
lib_path = Path(__file__).parent / 'lib'
sys.path.insert(0, str(lib_path))

import _bootstrap
_bootstrap.ensure()  # re-exec under `uv run` if ambient python lacks PyYAML

from requirements import BranchRequirements
from config import RequirementsConfig, project_has_config
from git_utils import get_current_branch, is_git_repo, resolve_project_root
from session import normalize_session_id
from session_metrics import SessionMetrics
from logger import get_logger
from hook_utils import extract_skill_name

# Default skill to requirement mapping (for backwards compatibility)
# Maps skill names to the requirement they satisfy
# Uses requirements-framework: namespace per ADR-006
DEFAULT_SKILL_MAPPINGS: dict[str, str | list[str]] = {
    # Review commands
    'requirements-framework:pre-commit': 'pre_commit_review',
    'requirements-framework:deep-review': 'pr_reviewed',
    'requirements-framework:v3-review': 'pr_reviewed',
    'requirements-framework:prove-review': 'pr_reviewed',
    # Validate team: arch-review satisfies ONE gate (was 4).
    'requirements-framework:arch-review': 'plan_validated',
    # Process skills (auto-satisfy a requirement when the skill completes)
    'requirements-framework:brainstorming': 'design_approved',
    'requirements-framework:writing-plans': 'plan_written',
    'requirements-framework:systematic-debugging': 'debugging_systematic',
    'requirements-framework:requesting-code-review': 'pre_commit_review',
    # Build gate: executing-plans flips implementation_done.
    'requirements-framework:executing-plans': 'implementation_done',
    # Verify gate (rename target of the old pre_push_verification).
    'requirements-framework:verification-before-completion': 'verified',
    # Removed (no longer gates): codex-review (now a conditional side-quest on
    # the Validate/Review teams) and test-driven-development (build-time TDD is
    # advisory; it no longer owns a gate).
    # Process skills with no auto-satisfy mapping (guidance-only):
    # subagent-driven-development, finishing-a-development-branch,
    # using-git-worktrees, dispatching-parallel-agents, receiving-code-review,
    # using-requirements-framework, writing-skills
}


def get_skill_requirement_mappings(config: RequirementsConfig) -> dict[str, list[str]]:
    """
    Build skill → requirements mapping from configuration.

    Scans all enabled requirements for 'satisfied_by_skill' field and builds
    a reverse mapping from skill name to requirement names. Multiple requirements
    can map to the same skill (they will all be satisfied when the skill completes).

    Args:
        config: Loaded RequirementsConfig instance

    Returns:
        Dict mapping skill names to lists of requirement names
    """
    mappings = {}

    for req_name in config.get_all_requirements():
        if not config.is_requirement_enabled(req_name):
            continue

        skill_name = config.get_attribute(req_name, 'satisfied_by_skill')
        if skill_name and isinstance(skill_name, str):
            if skill_name not in mappings:
                mappings[skill_name] = []
            mappings[skill_name].append(req_name)

    return mappings


# Gates the small-tier design shortcut satisfies alongside design_approved.
TIER_SHORTCUT_GATES: tuple[str, ...] = ('plan_written', 'plan_validated')


def apply_tier_shortcut(config, reqs, skill_name) -> list[str]:
    """Small-tier design shortcut (ADR-023 decision C).

    When `brainstorming` completes on a branch marked ``tier=small``, the
    plan/validate gates are satisfied too — recorded with method ``'tier'`` so
    state shows WHY they flipped (not a skill, not manual). Returns the list of
    gates satisfied (empty for any other skill or a non-small tier).
    """
    if skill_name != 'requirements-framework:brainstorming':
        return []
    if reqs.get_tier() != 'small':
        return []
    satisfied = []
    for gate in TIER_SHORTCUT_GATES:
        if not config.is_requirement_enabled(gate):
            continue
        reqs.satisfy(gate, config.get_scope(gate), method='tier',
                     metadata={'tier': 'small'})
        satisfied.append(gate)
    return satisfied


def main() -> int:
    """
    Hook entry point.

    Returns:
        Exit code (always 0 - don't block on auto-satisfy errors)
    """
    try:
        # Read hook input
        input_data = {}
        try:
            stdin_content = sys.stdin.read()
            if stdin_content:
                input_data = json.loads(stdin_content)
        except json.JSONDecodeError as e:
            # Log the error for debugging
            _log_error(f"JSON decode error: {e}\nInput: {stdin_content[:200] if stdin_content else '(empty)'}")
            return 0

        tool_name = input_data.get('tool_name', '')
        logger = get_logger(base_context={"hook": "AutoSatisfySkills"})

        # Only process Skill tool completions
        if tool_name != 'Skill':
            return 0

        tool_input = input_data.get('tool_input', {})
        skill_name = extract_skill_name(tool_input, logger)

        if not skill_name:
            return 0

        # Get project context from hook input when available.
        # This avoids resolving against the hook process cwd in cross-project workflows.
        hook_cwd = input_data.get('cwd')
        project_dir = resolve_project_root(start_dir=hook_cwd, verbose=False)

        # Check if project has requirements config (project-level or local override)
        if not project_has_config(project_dir):
            return 0  # No requirements config

        # Must be a git repo
        if not is_git_repo(project_dir):
            return 0

        # Get current branch
        branch = get_current_branch(project_dir)
        if not branch:
            return 0  # Detached HEAD

        # Get session ID from stdin (Claude Code always provides this)
        raw_session = input_data.get('session_id')
        if not raw_session:
            # This should NEVER happen - Claude Code always provides session_id
            logger.error("No session_id in hook input!", input_keys=list(input_data.keys()))
            return 0  # Fail open

        session_id = normalize_session_id(raw_session)

        # Load config
        config = RequirementsConfig(project_dir)

        # Build skill → requirements mappings from config + defaults
        # Config mappings take precedence over defaults
        # Convert defaults to list format for consistency
        skill_mappings = {
            k: v if isinstance(v, list) else [v]
            for k, v in DEFAULT_SKILL_MAPPINGS.items()
        }

        # Merge config mappings (extend lists, don't replace)
        for skill, req_list in get_skill_requirement_mappings(config).items():
            if skill in skill_mappings:
                # Add new requirements, avoiding duplicates
                for req in req_list:
                    if req not in skill_mappings[skill]:
                        skill_mappings[skill].append(req)
            else:
                skill_mappings[skill] = req_list

        # Check if this skill maps to any requirements
        if skill_name not in skill_mappings:
            return 0

        req_names = skill_mappings[skill_name]
        reqs = BranchRequirements(branch, session_id, project_dir)
        satisfied_reqs = []

        # Initialize session metrics for learning system
        metrics = SessionMetrics(session_id, project_dir, branch)

        # Satisfy all mapped requirements
        for req_name in req_names:
            if not config.is_requirement_enabled(req_name):
                continue  # Skip disabled requirements

            scope = config.get_scope(req_name)
            # Pass replan_ttl (if configured) so a branch-scoped plan expires and
            # forces a re-plan. get_ttl returns None when unconfigured -> identical
            # behavior to the previous unconditional satisfy().
            reqs.satisfy(
                req_name,
                scope,
                method='skill',
                metadata={'skill': skill_name},
                ttl=config.get_ttl(req_name),
            )
            satisfied_reqs.append(req_name)

            # Record requirement satisfaction in metrics
            metrics.record_requirement_satisfied(req_name, f'skill:{skill_name}')

        # Small-tier design shortcut (ADR-023): brainstorming completion on a
        # tier=small branch also satisfies the plan/validate gates, so a trivial
        # one-file fix doesn't get nudged through /writing-plans + /arch-review.
        for gate in apply_tier_shortcut(config, reqs, skill_name):
            metrics.record_requirement_satisfied(gate, 'tier:small')
            satisfied_reqs.append(gate)

        # Output success message (visible to user) before metrics save
        # so a metrics.save() failure doesn't suppress the log
        if satisfied_reqs:
            logger.info(
                "Auto-satisfied requirements from skill",
                requirements=satisfied_reqs,
                skill=skill_name,
            )

        # Record skill usage in metrics
        metrics.record_skill_use(skill_name)
        metrics.save()

        # Obsidian: log requirement satisfaction events
        if satisfied_reqs:
            try:
                if config.get_hook_config('obsidian', 'enabled', False) and \
                   config.get_hook_config('obsidian', 'update_on_requirement', True):
                    from obsidian import ObsidianSessionLogger
                    obs_logger = ObsidianSessionLogger(config)
                    for req_name in satisfied_reqs:
                        obs_logger.on_update(
                            session_id, project_dir, "requirement",
                            f"Satisfied `{req_name}` via /{skill_name}"
                        )
            except Exception:
                pass  # fail-open

    except Exception as e:
        # Fail silently - don't block on auto-satisfy errors
        import traceback
        _log_error(f"Error: {e}\nTraceback:\n{traceback.format_exc()}")

    return 0


def _log_error(message: str) -> None:
    """Log error for debugging via the central logger."""
    try:
        get_logger(base_context={"hook": "AutoSatisfySkills"}).error(message)
    except Exception:
        sys.stderr.write(f"auto-satisfy-skills: logging failed: {message[:200]}\n")


if __name__ == '__main__':
    sys.exit(main())
