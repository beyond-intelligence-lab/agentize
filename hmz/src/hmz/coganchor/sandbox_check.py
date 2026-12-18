"""Local controller startup dependencies and safe diagnostics."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _version(program: str) -> str:
    try:
        result = subprocess.run(
            [program, "--version"], capture_output=True, timeout=3, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    match = re.fullmatch(
        rb"bubblewrap (\d{1,6}\.\d{1,6}(?:\.\d{1,6})?)", result.stdout.strip()
    )
    return match[1].decode() if match else ""


def _installed() -> tuple[str, str]:
    if not sys.platform.startswith("linux") or sys.prefix == sys.base_prefix:
        return "", ""
    program = Path(sys.prefix) / "bin" / "bwrap"
    if not program.is_file():
        return "", ""
    version = _version(str(program))
    if version and tuple(map(int, version.split(".")[:2])) >= (0, 5):
        return str(program), version
    return "", ""


def controller_env() -> dict[str, str] | None:
    """Change only the new controller's search path, never the caller's."""
    program, _ = _installed()
    if not program:
        return None
    path = os.environ.get("PATH", os.defpath)
    return {**os.environ, "PATH": str(Path(program).parent) + os.pathsep + path}


def diagnostic(stderr: str) -> str:
    """Never echo arbitrary process output, paths or command arguments."""
    old = re.search(
        r"is bubblewrap (\d{1,6}\.\d{1,6}), which cannot mount over [^\n]*"
        r": this fence needs bubblewrap (\d{1,6}\.\d{1,6}) or later",
        stderr,
    )
    if old:
        return (
            f"bubblewrap {old[1]} is too old; this sandbox requires {old[2]} or later."
        )
    if "bwrap:" in stderr:
        return "bubblewrap could not start the sandbox."
    return ""


def doctor() -> dict[str, str | bool]:
    """Exercise the local controller, not just the version in the shell."""
    from hmz.coganchor import launch
    from hmz.coganchor.fence import READ, Fence, inside

    program, version = _installed()
    if not program and sys.platform.startswith("linux"):
        program = shutil.which("bwrap") or ""
        version = _version(program) if program else ""
    fence = Fence.of(rules=[("/", READ)], online=True, workdir="/", home=Path.home())
    try:
        probe = launch.run(
            inside(["/bin/true"], fence),
            cwd="/",
            timeout=10,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired, ValueError):
        problem = "Cannot run the local read-only sandbox probe."
    else:
        problem = ""
        if probe.returncode:
            problem = (
                diagnostic(probe.stderr)
                or f"Sandbox probe exited with status {probe.returncode}."
            )
    return {
        "ok": not problem,
        "diagnostic": problem,
        "bwrap": program,
        "version": version,
    }
