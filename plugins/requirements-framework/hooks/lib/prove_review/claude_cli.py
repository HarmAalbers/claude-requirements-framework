"""Run one model call through the headless `claude` CLI, on the user's own login."""

from __future__ import annotations

import json
import subprocess

from .models import ModelReply, ModelRequest

# Applies where the OS has a sandbox (macOS, or Linux with bubblewrap and socat).
_SANDBOX = json.dumps({"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True}})


class ModelError(RuntimeError):
    """The call gave no usable answer."""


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


def parse_reply(stdout: str) -> ModelReply:
    start = stdout.find('{"')
    try:
        reply = json.loads(stdout[start:]) if start >= 0 else None
    except json.JSONDecodeError:
        reply = None
    if not isinstance(reply, dict):
        raise ModelError(f"no JSON in reply: {stdout[:200]!r}")
    if reply.get("is_error") or not isinstance(reply.get("structured_output"), dict):
        raise ModelError(str(reply.get("result") or reply.get("subtype"))[:300])
    return ModelReply(reply["structured_output"], float(reply.get("total_cost_usd") or 0.0))


class ClaudeCli:
    """`Model` backed by the CLI. The prompt goes through stdin: diffs exceed argv limits."""

    def run(self, request: ModelRequest) -> ModelReply:
        try:
            done = subprocess.run(
                build_command(request), input=request.prompt, cwd=request.cwd,
                capture_output=True, text=True, timeout=request.timeout_s,
            )
        except subprocess.TimeoutExpired as e:
            raise ModelError(f"no answer within {request.timeout_s}s") from e
        except OSError as e:
            raise ModelError(f"cannot start claude: {e}") from e
        try:
            return parse_reply(done.stdout)
        except ModelError as e:
            raise ModelError(f"{e} {done.stderr[-200:]}".strip()) from e
