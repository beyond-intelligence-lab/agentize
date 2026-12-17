"""Research graph projections over immutable events."""

from __future__ import annotations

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
            edges[data["edge"]] = data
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
            job["status"] = data["status"]
            visit = visits[job["visit"]]
            running[job["visit"]] -= 1
            if not running[job["visit"]]:
                visit.update(status=data["status"], candidate=job["candidate"])
        elif kind == "published":
            visits[data["visit"]]["status"] = "published"
    for visit in visits.values():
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


def admit(state: Event, visit: str, role: str, lock: str) -> Fields:
    """Return a visit if all running assignments allow this one."""
    if visit not in state["visits"]:
        raise ValueError("Unknown visit.")
    current = state["visits"][visit]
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
