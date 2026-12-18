"""Open a local research console without managing graph IDs by hand."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from hmz import atomic, places
from hmz.cli import graph_console
from hmz.cli.tree import Call
from hmz.rpc import Code
from hmz.sdk import Refused


def _read(path: Path) -> dict[str, str]:
    binding = json.loads(path.read_bytes())
    if (
        not isinstance(binding, dict)
        or binding.keys() != {"repo", "graph"}
        or not isinstance(binding["repo"], str)
        or not Path(binding["repo"]).is_absolute()
        or not isinstance(binding["graph"], str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", binding["graph"])
    ):
        raise ValueError(f"Invalid workspace binding: {path}")
    return {"repo": binding["repo"], "graph": binding["graph"]}


def _open(call: Call, home: Path) -> dict[str, str]:
    args = call.given
    if args.resume is not None:
        if args.resume:
            state = call.client.call("graph.show", {"graph": args.resume})
            return {"graph": args.resume, "repo": state["repo"]}
        if not (home / "last.json").exists():
            raise ValueError(
                "No recent workspace. Use beyond or beyond --resume GRAPH."
            )
        binding = _read(home / "last.json")
    else:
        repo = (args.repo or Path.cwd()).resolve()
        key = hashlib.sha256(bytes(repo)).hexdigest()[:20]
        workspace = args.workspace.resolve() if args.workspace else home / key
        marker = workspace / ".beyond.json"
        if not marker.exists() and not marker.is_symlink():
            workspace.mkdir(parents=True, exist_ok=True)
            suffix = hashlib.sha256(bytes(workspace)).hexdigest()[:20]
            name = re.sub(r"[^A-Za-z0-9_-]", "-", repo.name)[:40] or "repo"
            binding = {"graph": f"{name}-{suffix}", "repo": str(repo)}
            call.client.call("graph.init", binding)
            atomic.creates(marker, json.dumps(binding), mode=0o600)
            return binding
        binding = _read(marker)
        if args.repo and binding["repo"] != str(repo):
            raise ValueError("Workspace belongs to another repository.")
    state = call.client.call("graph.show", {"graph": binding["graph"]})
    if state["repo"] != binding["repo"]:
        raise ValueError("Workspace does not match the local graph.")
    return binding


def main(argv: list[str] | None = None) -> int:
    """Start A in a new or existing research workspace."""
    parser = argparse.ArgumentParser(
        prog="beyond", description=__doc__, allow_abbrev=False
    )
    parser.add_argument(
        "--repo", type=Path, metavar="DIR", help="Git root (default: current directory)"
    )
    parser.add_argument(
        "--workspace", type=Path, metavar="DIR", help="research workspace directory"
    )
    parser.add_argument(
        "--resume",
        nargs="?",
        const="",
        metavar="GRAPH",
        help="reopen the last or named graph",
    )
    parser.add_argument(
        "task",
        nargs="?",
        help="initial message to A, or doctor to check sandbox startup",
    )
    args = parser.parse_args(argv)
    if args.resume is not None and any(
        x is not None for x in (args.repo, args.workspace, args.task)
    ):
        parser.error("--resume cannot be combined with --repo, --workspace or a task")
    args.agent = None
    call = Call(("graph", "console"), args)
    try:
        if args.task == "doctor" and not args.repo and not args.workspace:
            try:
                report = call.client.call("graph.doctor", {})
            except Refused as error:
                if error.code == Code.METHOD_NOT_FOUND:
                    raise ValueError(
                        "The running daemon predates doctor. Close idle HMZ clients "
                        "and retry after the daemon exits."
                    ) from error
                raise
            print("Local daemon: OK")
            if sys.platform.startswith("linux"):
                print(
                    f"Preferred bwrap: {report['bwrap'] or 'not found'} "
                    f"({report['version'] or 'unknown version'})"
                )
            if report["ok"]:
                print("Read-only sandbox: OK")
                return 0
            print(f"Read-only sandbox: FAILED. {report['diagnostic']}", file=sys.stderr)
            return 1
        home = places.state() / "beyond"
        binding = _open(call, home)
        args.graph = binding["graph"]
        console = graph_console.Console(call)
        status = console.rpc("status")
        home.mkdir(parents=True, exist_ok=True)
        atomic.writes(home / "last.json", json.dumps(binding), mode=0o600)
        mode = "paused" if status["paused"] else status["run"].get("status", "idle")
        console.emit(
            f"beyond | {console.repo} | {len(status['visits'])} visits | {mode}"
        )
        graph_console.interact(console, args.task)
    except (OSError, ValueError, Refused) as error:
        print(f"beyond: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        call.close()
    return 0
