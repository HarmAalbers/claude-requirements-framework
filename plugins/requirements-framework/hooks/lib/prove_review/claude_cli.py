"""Run one model call through the headless `claude` CLI, on the user's own login."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

from . import processes
from .models import ModelReply, ModelRequest

# Applies where the OS has a sandbox (macOS, or Linux with bubblewrap and socat).
_SANDBOX = json.dumps({"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}})


# What `claude` needs to log in. Cloud keys count only if it runs on that cloud.
_LOGIN = ("ANTHROPIC_", "CLAUDE_")
_CLOUD_LOGIN = {
    "CLAUDE_CODE_USE_BEDROCK": "AWS_",
    "CLAUDE_CODE_USE_VERTEX": "GOOGLE_",
    "CLAUDE_CODE_USE_FOUNDRY": "AZURE_",
}


class ModelError(RuntimeError):
    """The call gave no usable answer. It may still have cost money."""

    def __init__(self, message: str, cost_usd: float = 0.0):
        super().__init__(message)
        self.cost_usd = cost_usd


def build_command(request: ModelRequest) -> list[str]:
    tools = ",".join(request.tools)
    command = [
        "claude", "-p",
        "--model", request.model,
        "--output-format", "json",
        "--json-schema", json.dumps(request.schema),
        "--system-prompt", request.system,
        # Without these the user's own hooks and servers would run inside every call.
        "--setting-sources", "", "--strict-mcp-config",
        "--settings", _SANDBOX,
        "--no-session-persistence",
        "--tools", tools,
    ]
    return command + (["--allowedTools", tools] if tools else [])


def claude_environment(env: Mapping[str, str], path: Path | None = None) -> dict[str, str]:
    """`claude` runs reviewed code through its Bash tool, so it gets its login and no other secret."""
    login = _LOGIN + tuple(prefix for flag, prefix in _CLOUD_LOGIN.items() if env.get(flag))
    return {**processes.user_environment(env, path),
            **{k: v for k, v in env.items() if k.startswith(login)}}


def parse_reply(stdout: str) -> ModelReply:
    start = stdout.find('{"')
    try:
        reply = json.loads(stdout[start:]) if start >= 0 else None
    except json.JSONDecodeError:
        reply = None
    if not isinstance(reply, dict):
        raise ModelError(f"no JSON in reply: {stdout[:200]!r}")
    cost_usd = float(reply.get("total_cost_usd") or 0.0)
    if reply.get("is_error") or not isinstance(reply.get("structured_output"), dict):
        raise ModelError(str(reply.get("result") or reply.get("subtype"))[:300], cost_usd)
    return ModelReply(reply["structured_output"], cost_usd)


class ClaudeCli:
    """`Model` backed by the CLI. The prompt goes through stdin: diffs exceed argv limits."""

    def run(self, request: ModelRequest) -> ModelReply:
        try:
            cwd = Path(request.cwd)
            done = processes.run(build_command(request), cwd, claude_environment(os.environ, cwd),
                                 request.timeout_s, request.prompt)
        except OSError as e:
            raise ModelError(f"cannot start claude: {e}") from e
        if done.timed_out:
            raise ModelError(f"no answer within {request.timeout_s}s")
        try:
            return parse_reply(done.stdout)
        except ModelError as e:
            raise ModelError(f"{e} {done.stderr[-200:]}".strip(), e.cost_usd) from e
