"""A research map drawn from one status snapshot, without loading chat history."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from rich.console import Group
from rich.text import Text
from rich.tree import Tree

type Row = dict[str, Any]

_DETAIL_LIMIT = 110
_RECENT_JOBS = 4
_STATES = {
    "verified": ("✓", "green"),
    "published": ("◆", "bold green"),
    "work": ("●", "cyan"),
    "verify": ("●", "cyan"),
    "waiting": ("?", "yellow"),
    "failed": ("✗", "red"),
    "rejected": ("×", "red"),
    "selected": ("→", "cyan"),
    "deferred": ("◇", "yellow"),
}


def _short(value: str) -> str:
    line = " ".join(value.split())
    return line[: _DETAIL_LIMIT - 1] + "…" if len(line) > _DETAIL_LIMIT else line


def _visit(key: str, visit: Row, state: Row, jobs: list[str]) -> Text:
    status = visit["status"]
    symbol, color = _STATES.get(status, ("○", "default"))
    label = Text(f"{symbol} {key} ", style="bold")
    label.stylize(color)
    label.append(visit["node"])
    label.append(f"  [{status}]", style=color)
    if visit.get("held"):
        label.append(f"  paused by {visit['held']}", style="yellow")
    if visit.get("storage") == "archived":
        label.append("  archived", style="dim")
    if visit.get("after"):
        label.append(f"  after {visit['after']}", style="dim")
    if visit.get("goal"):
        label.append("\n  " + _short(visit["goal"]), style="dim")
    source = visit.get("from_job")
    if source:
        parent = state["jobs"][source]
        label.append(
            f"\n  Code from {parent['visit']}/{source} [{parent['status']}]",
            style="magenta",
        )
    elif visit.get("base"):
        label.append(f"\n  Shared base {visit['base'][:12]}", style="dim")
    if visit.get("candidate"):
        label.append(f"\n  Candidate {visit['candidate'][:12]}", style="dim")
    if jobs:
        label.append(f"\n  Jobs ({len(jobs)})  ", style="dim")
        recent = jobs[-_RECENT_JOBS:]
        running = [
            jid
            for jid in jobs[:-_RECENT_JOBS]
            if state["jobs"][jid]["status"] == "running"
        ]
        if len(jobs) > len(recent) + len(running):
            label.append("…  ", style="dim")
        for jid in running + recent:
            job = state["jobs"][jid]
            label.append(
                f"{jid} {job['role']} {job['status']}  ",
                style=_STATES.get(job["status"], ("", "cyan"))[1],
            )
    return label


def _edge(key: str, edge: Row) -> Text:
    decision = edge["decision"]
    symbol, color = _STATES[decision]
    label = Text(f"{symbol} {key} -> {edge['target']} [{decision}]", style=color)
    if edge.get("proposal"):
        label.append(f"  from {edge.get('job', 'B')}", style="dim")
        if decision == "deferred":
            label.append("  needs approval", style="bold yellow")
    if edge.get("reason"):
        label.append("\n  " + _short(edge["reason"]), style="dim")
    return label


def diagram(state: Row, width: int) -> Group:
    """Traverse visits and paths separately, including edge-to-edge forks."""
    run, visits, edges = state["run"], state["visits"], state["edges"]
    header = Text(f"Graph r{state['revision']}", style="bold cyan")
    if state["paused"]:
        header.append("  PAUSED", style="bold yellow")
    mode = run.get("status", "idle")
    header.append("  ·  B ")
    if run:
        header.append(f"{run['run']} ")
    header.append("step limit reached" if mode == "limit" else mode)
    if run:
        header.append(f"  ·  {run['steps']}/{run['limit']} steps")
    title = Text(f"Visits {len(visits)}  ·  Paths {len(edges)}", style="bold")
    jobs: dict[str, list[str]] = defaultdict(list)
    active = 0
    for jid, job in state["jobs"].items():
        jobs[job["visit"]].append(jid)
        active += job["status"] == "running"
    title.append(f"  ·  Running jobs {active}")
    pending = [
        k for k, e in edges.items() if e.get("proposal") and e["decision"] == "deferred"
    ]
    pending.extend(k for k, q in state["questions"].items() if q["route"] == "user")
    notes = Text()
    if pending:
        notes.append(
            "Approval / reply needed: " + ", ".join(pending) + "  ·  /pending\n",
            "bold yellow",
        )
    if error := run.get("error") or run.get("last", {}).get("error"):
        notes.append("! B: " + _short(error) + "\n", "red")
    children: dict[str, list[str]] = defaultdict(list)
    for vid, visit in visits.items():
        children[visit.get("via") or ""].append(vid)
    for eid, edge in edges.items():
        children[edge["source"]].append(eid)
    tasks: dict[str, list[Text]] = defaultdict(list)
    for tid, item in state["queue"].items():
        status = item["status"]
        if status in {"failed", "interrupted", "queued"}:
            detail = item.get("summary") or item.get("task", "")
            tasks[item["visit"]].append(
                Text(
                    f"{tid} {item['op']} [{status}]  {_short(detail)}",
                    style="red" if status == "failed" else "yellow",
                )
            )
    root = Tree(title, guide_style="dim cyan")
    depth_limit = max(2, (width - 32) // 4)
    stack = [(root, key, 1) for key in reversed(children[""])]
    while stack:
        parent, key, depth = stack.pop()
        if depth > depth_limit:
            source = visits[key]["via"] if key in visits else edges[key]["source"]
            parent = root.add(Text(f"Continued from {source}", style="dim"))
            depth = 2
        if key in visits:
            branch = parent.add(_visit(key, visits[key], state, jobs[key]))
            for task in tasks[key]:
                branch.add(task)
        else:
            branch = parent.add(_edge(key, edges[key]))
        stack.extend((branch, child, depth + 1) for child in reversed(children[key]))
    if not visits:
        root.add(Text("No visits yet.", style="dim"))
    notes.rstrip()
    return Group(header, notes, root) if notes else Group(header, root)
