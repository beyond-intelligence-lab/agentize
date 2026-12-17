"""Single-machine graph controller. Never hold the admission lock during a turn."""

from __future__ import annotations

import contextlib
import json
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Never

from hmz import atomic, places
from hmz.rpc import Code, RpcError
from hmz.runtime import graph_git as git
from hmz.runtime.graph import Event, Fields, admit, project, verdict
from hmz.runtime.graph_pool import pool, profile

if TYPE_CHECKING:
    from hmz.rpc import Call, Handler

_gate = threading.RLock()
_active: set[tuple[str, str]] = set()
_resolving: set[tuple[str, str]] = set()


class History:
    """Ordered, per-graph events, written by the local daemon."""

    def __init__(self, name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
            raise ValueError("Invalid graph name.")
        self.root = places.state() / "graphs" / name
        self.log = self.root / "events"

    def read(self) -> list[Event]:
        return [json.loads(p.read_bytes()) for p in sorted(self.log.glob("*.json"))]

    def record(self, kind: str, data: Fields) -> Fields:
        with _gate:
            seq = 1 + len(list(self.log.glob("*.json")))
            event = {"seq": seq, "at": time.time(), "kind": kind, "data": data}
            atomic.writes(self.log / f"{seq:012}.json", json.dumps(event), mode=0o600)
        return data


def _prepare(history: History, state: Event, op: str, params: Fields) -> Fields:
    visit = params["visit"]
    lock = params.get("lock", "")
    current = admit(state, visit, op, lock)
    job = f"J{len(state['jobs']) + 1}"
    path = Path(current["path"])
    task = params["task"]
    decisions = [
        (q["text"], q["reply"])
        for q in state["questions"].values()
        if q["visit"] == visit and q["route"] == "closed"
    ]
    if decisions:
        task += f"\nPrior decisions: {json.dumps(decisions, ensure_ascii=False)}"
    task += (
        "\nIf a decision is required, end this turn with only HMZ_ASK: "
        "followed by your question. Do not guess."
    )
    if state["profile"]:
        shared = git.context(Path(state["repo"]), current["base"], op)
        if shared:
            task += f"\n\nShared context at {current['base']}:\n{shared}"
    candidate = ""
    if op == "verify":
        if current["status"] == "ready":
            candidate = current.get("candidate", "")
        if not candidate:
            candidate = git.snapshot(path, current["base"], visit)
        path = path.parent / job
        git.checkout(Path(state["repo"]), path, candidate)
        task += (
            f"\nIndependently verify commit {candidate}. Do not modify it. "
            f"If it passes, start your answer with exactly this line:\nPASS {candidate}\n"
            "If a decision is needed, use HMZ_ASK: instead. "
            "Otherwise start with FAIL. Explain your evidence on subsequent lines."
        )
    return history.record(
        "started",
        {
            "job": job,
            "role": op,
            "visit": visit,
            "path": str(path),
            "lock": lock,
            "agent": params["agent"],
            "policy": state["feedback"]["policy"],
            "conductor": state["feedback"]["conductor"]
            or params.get("conductor")
            or params["agent"],
            "task": task,
            "base": current["base"],
            "fingerprint": state["profile"].get("fingerprint", ""),
            "candidate": candidate,
        },
    )


def _run(history: History, job: Fields, slot: str) -> Fields:
    from hmz.sdk import Refused
    from hmz.sdk.client import Client

    candidate = job["candidate"]
    task = job["task"]
    try:
        with Client.local() as client:
            chats = client.chats
            started = chats.start(
                job["path"],
                task,
                agent=job["agent"],
                slot=slot,
                permission="read-only" if candidate else "workspace-write",
                remember=False,
            )
            history.record(
                "chat", {"job": job["job"], "chat": started.chat, "slot": started.slot}
            )
            with chats.follow(started.workspace, started.slot) as turn:
                answer = turn.wait()
            if turn.done:
                with contextlib.suppress(Refused, TimeoutError):
                    chats.rest(started.chat)
            if not turn.done or turn.failed or not answer:
                _incomplete(turn.failed, turn.ended, turn.notes)
    except Exception as error:
        history.record(
            "failed", {"job": job["job"], "status": "failed", "error": str(error)}
        )
        raise ValueError(str(error)) from error
    if answer.startswith("HMZ_ASK:") and (
        text := answer.removeprefix("HMZ_ASK:").strip()
    ):
        return history.record(
            "question",
            {
                "job": job["job"],
                "visit": job["visit"],
                "chat": started.chat,
                "candidate": candidate,
                "status": "waiting",
                "question": "Q" + job["job"][1:],
                "text": text,
                "policy": job["policy"],
                "conductor": job["conductor"],
                "route": "user" if job["policy"] == "user" else "B",
            },
        )
    return history.record(
        "finished",
        {
            "job": job["job"],
            "visit": job["visit"],
            "chat": started.chat,
            "answer": answer,
            "candidate": candidate,
            "status": verdict(candidate, answer) if candidate else "worked",
        },
    )


def _incomplete(failed: str, ended: tuple[str, str] | None, notes: list[str]) -> Never:
    raise ValueError(
        failed or (ended and ended[1]) or " ".join(notes) or "No completed answer."
    )


def _resolve(history: History, question: str) -> Fields:
    from hmz.sdk.client import Client

    key = (str(history.root), question)
    with _gate:
        events = history.read()
        if not events:
            raise ValueError("Unknown graph.")
        state = project(events)
        q = state["questions"].get(question, {})
        if q.get("route") != "B" or key in _resolving:
            raise ValueError("Not a pending conductor question.")
        goal = state["visits"][q["visit"]]["goal"]
        _resolving.add(key)
    try:
        reply = ""
        chat = ""
        try:
            with Client.local() as client:
                started = client.chats.start(
                    state["repo"],
                    f"Graph decision for {goal}. Worker asks: {q['text']}\n"
                    "Do not run commands. Reply HMZ_ANSWER: followed by your decision "
                    "or reply only ABSTAIN if uncertain.",
                    agent=q["conductor"],
                    permission="read-only",
                    remember=False,
                )
                chat = started.chat
                with client.chats.follow(started.workspace, started.slot) as turn:
                    answer = turn.wait() or ""
                if turn.done and not turn.failed and answer.startswith("HMZ_ANSWER: "):
                    reply = answer.removeprefix("HMZ_ANSWER: ").strip()
                if turn.done:
                    client.chats.rest(chat)
        except (OSError, ValueError, RuntimeError):
            reply = ""
        if reply and reply.upper() != "ABSTAIN":
            return history.record(
                "decision",
                {
                    "question": question,
                    "reply": reply,
                    "by": "B",
                    "decision_chat": chat,
                },
            )
        escalate = q["policy"] == "b-first"
        return history.record(
            "escalated" if escalate else "blocked",
            {
                "question": question,
                "route": "user" if escalate else "B",
                "decision_chat": chat,
            },
        )
    finally:
        with _gate:
            _resolving.discard(key)


def _apply(op: str, params: Fields) -> Event:
    name = params["graph"]
    history = History(name)
    if op == "resolve":
        return _resolve(history, params["question"])
    with _gate:
        events = history.read()
        if op == "init":
            if events:
                raise ValueError("Graph already exists.")
            history.log.mkdir(parents=True, exist_ok=True)
            return history.record("init", git.initialize(params["repo"], f"hmz/{name}"))
        if not events:
            raise ValueError("Unknown graph.")
        if op == "history":
            return {"events": events}
        state = project(events)
        if op == "feedback":
            if params["policy"] not in {"user", "b-first", "b-only"}:
                raise ValueError("Unknown feedback policy.")
            return history.record(
                "feedback",
                {"policy": params["policy"], "conductor": params.get("conductor", "")},
            )
        if op == "questions":
            return {
                "questions": {
                    k: v
                    for k, v in state["questions"].items()
                    if v["route"] != "closed"
                }
            }
        if op == "answer":
            q = state["questions"].get(params["question"], {})
            if q.get("route") != "user" or not params["reply"].strip():
                raise ValueError("Expected a pending user question and nonempty reply.")
            return history.record(
                "decision",
                {
                    "question": params["question"],
                    "reply": params["reply"],
                    "by": "user",
                },
            )
        if op == "recover":
            from hmz.sdk.client import Client

            jid = params["job"]
            orphan = state["jobs"].get(jid, {})
            if (
                orphan.get("status") != "running"
                or (name, jid) in _active
                or not orphan.get("chat")
            ):
                raise ValueError("No recoverable orphan with a recorded chat.")
            with Client.local() as client:
                if client.chats.get(orphan["chat"]).state not in {"resting", "failed"}:
                    raise ValueError("Chat has not stopped.")
            return history.record(
                "failed",
                {
                    "job": jid,
                    "status": "failed",
                    "error": "Interrupted. Inspect worktree before retry.",
                },
            )
        if op == "configure":
            if state["jobs"]:
                raise ValueError("Environment pinned by first job.")
            return {"profile": history.record("configure", profile(params))}
        if op == "show":
            return state
        if op in {"pause", "resume"}:
            history.record(op, {})
            return {"paused": op == "pause"}
        if op == "edge":
            if (
                params["source"] not in state["visits"]
                and params["source"] not in state["edges"]
            ):
                raise ValueError("Unknown edge source.")
            if params["decision"] not in {"selected", "deferred", "rejected"}:
                raise ValueError("Invalid decision.")
            return history.record(
                "edge",
                {
                    "edge": f"E{len(state['edges']) + 1}",
                    **{
                        k: params[k] for k in ("source", "target", "reason", "decision")
                    },
                },
            )
        if state["paused"]:
            raise ValueError("Graph paused.")
        repo, branch = Path(state["repo"]), state["branch"]
        if op == "visit":
            after = params.get("after", "")
            if after and any(
                state["visits"].get(v, {}).get("status") != "published"
                for v in after.split(",")
            ):
                raise ValueError("Required visits not published.")
            via = params.get("via", "")
            edge = state["edges"].get(via, {})
            if via and (
                edge.get("target") != params["node"]
                or edge.get("decision") != "selected"
            ):
                raise ValueError("Expected a selected path to this node.")
            visit = f"V{len(state['visits']) + 1}"
            path = repo.parent / f".hmz-graph-{name}" / visit
            base = git.git(repo, "rev-parse", f"refs/heads/{branch}")
            git.checkout(repo, path, base)
            return history.record(
                "visit",
                {
                    "visit": visit,
                    "path": str(path),
                    "base": base,
                    "node": params["node"],
                    "goal": params["goal"],
                    "via": via,
                    "after": after,
                },
            )
        if op == "publish":
            current = state["visits"].get(params["visit"], {})
            if current.get("status") != "verified":
                raise ValueError("Only a verified visit can be published.")
            git.publish(repo, branch, current["base"], current["candidate"])
            return history.record(
                "published", {"visit": params["visit"], "commit": current["candidate"]}
            )
        slot = "chat:" + secrets.token_hex(16)
        if state["profile"]:
            pool.acquire(slot, state["profile"])
        try:
            job = _prepare(history, state, op, params)
            _active.add((name, job["job"]))
        except Exception:
            pool.release(slot)
            raise
    try:
        result = _run(history, job, slot)
    finally:
        pool.release(slot)
        with _gate:
            _active.discard((name, job["job"]))
    if result.get("route") == "B":
        decision = _resolve(history, result["question"])
        return {
            **result,
            **decision,
            "route": "closed" if "reply" in decision else decision["route"],
        }
    return result


def _handle(call: Call) -> Event:
    try:
        return _apply(call.method.split(".")[1], call.params)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        raise RpcError(Code.REFUSED, str(error)) from error


METHODS: dict[str, Handler] = {
    f"graph.{op}": _handle
    for op in (
        "init",
        "feedback",
        "questions",
        "answer",
        "resolve",
        "recover",
        "configure",
        "show",
        "history",
        "visit",
        "edge",
        "work",
        "verify",
        "publish",
        "pause",
        "resume",
    )
}
