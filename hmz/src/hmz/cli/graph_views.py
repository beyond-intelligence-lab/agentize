"""Read-only renderers over a graph revision."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

type Row = dict[str, Any]

HELP = """\
/graph          Show visits and exploration paths
/pending        List decisions, paused branches and unfinished work
/compare V1 V2  Compare recorded jobs and candidate commits
/usage          Show session usage
/compact        Compact the foreground conversation
/quit           Leave the console without stopping B
/help           Show these commands"""


def _graph(state: Row) -> str:
    run = state["run"]
    mode = "paused" if state["paused"] else run.get("status", "idle")
    lines = [f"Graph r{state['revision']} | {mode}"]
    children: dict[str, list[str]] = {}
    labels: dict[str, str] = {}
    for key, visit in state["visits"].items():
        children.setdefault(visit.get("via") or "", []).append(key)
        label = f"{key} {visit['node']} [{visit['status']}]"
        if visit.get("held"):
            label += f" paused by {visit['held']}"
        if visit.get("after"):
            label += f" after {visit['after']}"
        labels[key] = label
    for key, edge in state["edges"].items():
        children.setdefault(edge["source"], []).append(key)
        labels[key] = f"{key} -> {edge['target']} [{edge['decision']}] {edge['reason']}"
    stack = [(key, "") for key in reversed(children.get("", []))]
    while stack:
        key, indent = stack.pop()
        lines.append(indent + labels[key])
        stack.extend(
            (child, indent + "  ") for child in reversed(children.get(key, []))
        )
    if not labels:
        lines.append("No visits yet.")
    return "\n".join(lines)


def _pending(state: Row) -> str:
    lines = ["Graph paused"] if state["paused"] else []
    for owner in ("user", "B"):
        for key, q in state["questions"].items():
            if q["route"] == owner:
                lines.append(f"{owner} | {key} {q['visit']}: {q['text']}")
    for key, v in state["visits"].items():
        if v.get("held"):
            lines.append(f"{key} paused by {v['held']}")
    for key, item in state["queue"].items():
        if item["status"] in {"queued", "interrupted"}:
            lines.append(f"{key} {item['visit']} {item['status']}: {item['task']}")
    for key, job in state["jobs"].items():
        if job["status"] == "running":
            lines.append(f"{key} {job['visit']} running: {job['agent']}")
    return "\n".join(lines) or "Nothing pending."


def render(command: str, state: Row, history: Iterable[Row]) -> str:
    """Render a whitelisted view; only comparison consumes history."""
    match command.split():
        case ["/help"]:
            return HELP
        case ["/graph"]:
            return _graph(state)
        case ["/pending"]:
            return _pending(state)
        case ["/compare", left, right] if left != right:
            if left not in state["visits"] or right not in state["visits"]:
                raise ValueError("Unknown visit. See /graph.")
        case _:
            raise ValueError("Expected /graph, /pending, /compare V1 V2 or /help.")

    evidence: dict[str, str] = {}
    for event in history:
        if event["seq"] > state["revision"]:
            break
        if event["kind"] in {"finished", "failed", "question"}:
            data = event["data"]
            evidence[data["job"]] = (
                data.get("answer") or data.get("error") or data.get("text", "")
            )
    lines: list[str] = []
    for key in (left, right):
        visit = state["visits"][key]
        lines.extend(
            (
                f"{key} {visit['node']} [{visit['status']}] {visit['goal']}",
                f"  base: {visit['base']}  candidate: {visit.get('candidate') or '-'}",
            )
        )
        for jid, job in state["jobs"].items():
            if job["visit"] == key:
                lines.append(f"  {jid} {job['role']} [{job['status']}]")
                if evidence.get(jid):
                    lines.extend("    " + line for line in evidence[jid].splitlines())
    return "\n".join(lines)
