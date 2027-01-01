"""Run a command that may hang, fork or read its environment for secrets."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

_SECRET = re.compile(r"TOKEN|SECRET|KEY|PASSW|CREDENTIAL|AUTH", re.IGNORECASE)
# The start script saves the user's PATH here before uv puts its own Python in front.
_SAVED_PATH = "PROVE_REVIEW_PATH"


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False


def user_environment(env: Mapping[str, str], path: Path | None = None) -> dict[str, str]:
    """The user's environment for running reviewed code: no secrets, nothing of ours.

    Given a checkout, temp files go next to it, so that they are removed with it.
    """
    clean = {k: v for k, v in env.items() if not _SECRET.search(k)}
    if _SAVED_PATH in clean:
        clean["PATH"] = clean.pop(_SAVED_PATH)
        clean.pop("VIRTUAL_ENV", None)
    if path:
        scratch = path.parent / "tmp"
        scratch.mkdir(exist_ok=True)
        clean["TMPDIR"] = str(scratch)
    return clean


def run(command: list[str], cwd: Path, env: Mapping[str, str], timeout_s: float,
        stdin: str = "") -> Completed:
    """Run to the end or the time limit, then stop whatever the command left running.

    Output goes to files, because a leftover process holding a pipe open would block us.
    """
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out, \
            tempfile.TemporaryFile() as err:
        given.write(stdin.encode(errors="replace"))
        given.seek(0)
        process = subprocess.Popen(command, cwd=cwd, env=dict(env), stdin=given, stdout=out,
                                   stderr=err, start_new_session=True)
        timed_out = False
        try:
            process.wait(timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            _stop_group(process)
        return Completed(process.returncode, _read(out), _read(err), timed_out)


def _stop_group(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass  # everything had ended already
    process.wait()


def _read(stream) -> str:
    stream.seek(0)
    return stream.read().decode(errors="replace")
