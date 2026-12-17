"""Research graph projections over immutable events."""

from __future__ import annotations

import json
from typing import Any

type Fields = dict[str, str]
type Event = dict[str, Any]


def project(events: list[Event]) -> Event:
    """Reconstruct the compact view without retaining agent transcripts."""
    visits: dict[str, Fields] = {}
    edges: dict[str, Fields] = {}
    jobs: dict[str, Fields] = {}
    running: dict[str, int] = {}
    paused = False
    profile: Fields = {}
    feedback = {"policy": "b-only", "conductor": ""}
    questions: dict[str, Fields] = {}
    holds: set[str] = set()
    for seq, event in enumerate(events, 1):
        if event["seq"] != seq:
            raise ValueError("Incomplete graph history.")
        kind, data = event["kind"], event["data"]
        if kind == "feedback":
            feedback = data
        elif kind in {"decision", "blocked", "escalated"}:
            question = questions[data["question"]]
            question.update(data)
            if kind == "decision":
                question["route"] = "closed"
        elif kind == "configure":
            profile = data
        elif kind == "visit":
            visits[data["visit"]] = {**data, "status": "open"}
        elif kind == "edge":
            edges[data["edge"]] = dict(data)
        elif kind == "decide":
            edges[data["edge"]].update(data)
        elif kind in {"archive", "restore"}:
            visits[data["visit"]].update(data)
        elif kind in {"pause", "resume"} and "visit" in data:
            if kind == "pause":
                holds.add(data["visit"])
            else:
                holds.discard(data["visit"])
        elif kind in {"pause", "resume"}:
            paused = kind == "pause"
        elif kind == "started":
            jobs[data["job"]] = {
                k: v for k, v in data.items() if k not in {"task", "path"}
            }
            jobs[data["job"]]["status"] = "running"
            running[data["visit"]] = running.get(data["visit"], 0) + 1
            visits[data["visit"]]["status"] = data["role"]
        elif kind == "chat":
            jobs[data["job"]].update(data)
        elif kind in {"finished", "failed", "question"}:
            if kind == "question":
                questions[data["question"]] = dict(data)
            job = jobs[data["job"]]
            if "measurement" in data:
                job["measurement"] = data["measurement"]
            if "report" in data:
                job["report"] = data["report"]
                for proposal in json.loads(data["proposals"]):
                    edges[proposal["edge"]] = proposal
            job["status"] = data["status"]
            visit = visits[job["visit"]]
            running[job["visit"]] -= 1
            if not running[job["visit"]]:
                visit.update(status=data["status"], candidate=job["candidate"])
        elif kind == "published":
            visits[data["visit"]]["status"] = "published"
    for key, visit in visits.items():
        parent = origin(edges, visit.get("via", ""))
        if key in holds or visits.get(parent, {}).get("held"):
            visit["held"] = key if key in holds else visits[parent]["held"]
        if visit["status"] == "waiting":
            visit["status"] = "ready"
    for q in questions.values():
        if q["route"] != "closed":
            visits[q["visit"]]["status"] = "waiting"
    return {
        "questions": questions,
        "feedback": feedback,
        **events[0]["data"],
        "revision": len(events),
        "profile": profile,
        "visits": visits,
        "edges": edges,
        "jobs": jobs,
        "paused": paused,
    }


def origin(edges: dict[str, Fields], source: str) -> str:
    """Trace edge-on-edge proposals to their originating visit."""
    while source in edges:
        source = edges[source]["source"]
    return source


def overview(events: list[Event], state: Event, *, live: bool) -> Event:
    """Project the current exploration without replaying interrupted assignments."""
    result = {
        k: state[k]
        for k in ("revision", "paused", "visits", "edges", "jobs", "questions")
    }
    nodes: dict[str, list[str]] = {}
    for key, v in state["visits"].items():
        nodes.setdefault(v["node"], []).append(key)
    run: Event = {}
    queue: dict[str, Fields] = {}
    for event in events:
        kind, d = event["kind"], event["data"]
        if kind == "explore":
            run = {**d, "steps": 0, "guidance": []}
            queue = {}
        elif kind == "steer":
            run["guidance"].append(d["message"])
        elif kind == "plan":
            run.update(steps=run["steps"] + 1, last=d)
        elif kind == "queued":
            queue[d["id"]] = {**d, "status": "queued"}
        elif kind == "started" and d.get("assignment") in queue:
            queue[d["assignment"]].update(status="running", job=d["job"])
        elif kind == "settled":
            queue[d["id"]].update(d)
        elif kind == "ended":
            run.update(d)
    if run.get("status") == "running" and not live:
        run["status"] = "interrupted"
        for item in queue.values():
            if item["status"] in {"queued", "running"}:
                item["status"] = "interrupted"
    return dict(result, nodes=nodes, run=run, queue=queue)


def admit(state: Event, visit: str, role: str, lock: str) -> Fields:
    """Return a visit if all running assignments allow this one."""
    if visit not in state["visits"]:
        raise ValueError("Unknown visit.")
    current = state["visits"][visit]
    if current.get("storage") == "archived":
        raise ValueError("Restore the archived visit first.")
    if current.get("held"):
        raise ValueError("Visit paused.")
    if current["status"] == "waiting":
        raise ValueError("Visit has pending decisions.")
    if current["status"] == "ready" and current.get("candidate") and role != "verify":
        raise ValueError("Resume verification of the frozen candidate first.")
    if current["status"] in {"verified", "published"}:
        raise ValueError("Visit sealed. Start a new visit.")
    for job in state["jobs"].values():
        if job["status"] != "running":
            continue
        if lock and job["lock"] == lock:
            raise ValueError("Resource busy.")
        if job["visit"] == visit and "verify" in {role, job["role"]}:
            raise ValueError("Verification requires exclusive access.")
    return current


def verdict(candidate: str, answer: str) -> str:
    """Require explicit acceptance of this exact snapshot."""
    if candidate and answer.partition("\n")[0].strip() == f"PASS {candidate}":
        return "verified"
    return "rejected"
