"""Read-only renderers over a graph revision."""

from __future__ import annotations

import json
import textwrap
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

type Row = dict[str, Any]

_ACTIONS = {
    "explore": ("Start exploration with B", "让 B 开始探索"),
    "steer": ("Guide B", "向 B 发送指导"),
    "edge": ("Add a path", "添加研究路径"),
    "decide": ("Review a path", "决定研究路径"),
    "pause": ("Pause new work", "暂停派发新任务"),
    "resume": ("Resume scheduling", "恢复任务调度"),
    "answer": ("Answer a question", "答复问题"),
    "resolve": ("Ask B to resolve a question", "交给 B 处理问题"),
    "publish": ("Publish verified commit locally", "将已验证提交发布到本地共享分支"),
    "archive": ("Archive and remove worktree", "归档并移除工作树"),
    "restore": ("Restore worktree", "恢复工作树"),
}
_FIELDS = {
    "message": ("Message", "内容"),
    "steps": ("Max planning steps", "规划步数上限"),
    "visit": ("Visit", "节点访问"),
    "source": ("From", "起点"),
    "target": ("To", "终点"),
    "edge": ("Path", "路径"),
    "decision": ("Decision", "决定"),
    "reason": ("Reason", "理由"),
    "question": ("Question", "问题"),
    "reply": ("Reply", "答复"),
}


def proposal(actions: list[Row], agent: str, *, chinese: bool) -> str:
    """Render the exact ordered actions awaiting confirmation, not model prose."""
    lang = int(chinese)
    lines = ["", ("Pending approval · not executed", "等待确认 · 尚未执行")[lang]]
    for index, item in enumerate(actions, 1):
        op, params = item["op"], item["params"]
        lines.append(f"  {index}. {_ACTIONS[op][lang]}")
        if op == "explore":
            lines.append(f"     B · {agent}")
        if op in {"pause", "resume"} and "visit" not in params:
            lines.append(("     Scope: entire graph", "     范围: 整张研究图")[lang])
        for key, labels in _FIELDS.items():
            if key in params:
                value = str(params[key]).replace("\n", "\n       ")
                label = (
                    ("Goal", "研究目标")[lang]
                    if op == "explore" and key == "message"
                    else labels[lang]
                )
                lines.append(f"     {label}: {value}")
    lines.extend(
        [
            "",
            ("Confirm: yes to execute / no to cancel", "输入 yes 执行  /  no 取消")[
                lang
            ],
        ]
    )
    return "\n".join(lines)


def receipt(op: str, result: Row, *, chinese: bool) -> str:
    """Only describe the operation acknowledged by the daemon."""
    lang = int(chinese)
    if op == "explore":
        return (
            f"B started exploration {result['run']}. Follow progress with /graph.",
            f"B 已启动探索 {result['run']}。输入 /graph 查看进度。",
        )[lang]
    if op == "resolve" and result.get("route"):
        return (f"Still waiting for {result['route']}", f"仍需 {result['route']} 答复")[
            lang
        ] + f" · {result['question']}"
    title = ("Done", "已执行")[lang]
    facts = [
        str(result[k])
        for k in (
            "run",
            "visit",
            "edge",
            "question",
            "decision",
            "reply",
            "commit",
            "digest",
        )
        if result.get(k)
    ]
    if "bytes" in result:
        facts.append(f"{result['bytes']} bytes")
    return " · ".join([title, _ACTIONS[op][lang], *facts])


def _values(values: Row) -> str:
    return "  ·  ".join(f"{k}: {v}" for k, v in values.items()) or "—"


def usage(data: Row) -> str:
    """Keep estimates and context occupancy separate from billed totals."""
    lines = ["Token usage", "  Native: " + _values(data["native"])]
    for session in data["sessions"].values():
        lines.extend(
            [
                f"  {session['role']} · {session['chat']}",
                "    " + _values(session["counts"]),
                "    Context: " + _values(session["context"]),
            ]
        )
    if data["unavailable"]:
        lines.append("  Unavailable: " + ", ".join(data["unavailable"]))
    if data["estimated"]:
        lines.append("  Estimated: " + _values(data["estimated"]))
    lines.append(
        _values(
            {
                k: v
                for k, v in data.items()
                if k not in {"native", "sessions", "unavailable", "estimated"}
            }
        )
    )
    return "\n".join(lines)


HELP = """\
/graph          Show visits and exploration paths
/research       Inspect reported evidence, proposals and patch usage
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
        if visit.get("storage") == "archived":
            label += " (archived)"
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
    for eid, edge in state["edges"].items():
        if edge.get("proposal") and edge["decision"] == "deferred":
            lines.append(
                f"user | {eid} {edge['source']} -> {edge['target']}: {edge['reason']}"
            )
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


def _lineage(state: Row, visit: Row) -> str:
    source = visit.get("from_job")
    base = visit["base"][:12]
    if not source:
        return f"shared @ {base}"
    job = state["jobs"][source]
    return f"{job['visit']}/{source} [{job['status']}] @ {base} | shared @ {visit['shared'][:12]}"


def _comparison(state: Row, left: str, right: str) -> str:
    records: list[Row] = []
    for key in (left, right):
        visit = state["visits"][key]
        job = next(
            (
                j
                for j in state["jobs"].values()
                if j["visit"] == key
                and j["status"] == "verified"
                and j.get("candidate")
                and j["candidate"] == visit.get("candidate")
            ),
            None,
        )
        if not job or not job.get("measurement"):
            return f"Not comparable: {key} lacks a current verified measurement."
        if not job.get("fingerprint"):
            return f"Not comparable: {key} environment unknown."
        records.append(
            {**json.loads(job["measurement"]), "environment": job["fingerprint"]}
        )
    a, b = records
    for field in ("environment", "protocol"):
        if a[field] != b[field]:
            return f"Not comparable: {field} mismatch."
    common = sorted(a["metrics"].keys() & b["metrics"].keys())
    if not common:
        return "Not comparable: no common metrics."
    return "\n".join(
        [
            f"Verification reports | {left} -> {right}",
            *(
                f"  {name}: {a['metrics'][name]} -> {b['metrics'][name]}"
                for name in common
            ),
        ]
    )


def _research(state: Row) -> str:
    usage = state["patches"]
    lines = [
        (
            f"Research r{state['revision']} | {usage['count']} patches | "
            f"{usage['bytes']} bytes / 64 MiB | {usage['limit'] - usage['bytes']} bytes free"
        )
    ]
    for vid, v in state["visits"].items():
        lines.append(
            f"{vid} {v['node']} via {v.get('via') or 'root'} | "
            f"{v['status']} | {v.get('storage', 'live')}"
        )
        lines.append(f"  Code: {_lineage(state, v)}")
        reported = False
        for jid, j in state["jobs"].items():
            if j["visit"] != vid:
                continue
            if j.get("measurement"):
                reported = True
                data = json.loads(j["measurement"])
                lines.extend(
                    [
                        f"  {jid} verification report [{j['status']}] @ {j['candidate'][:12]}",
                        f"    Protocol: {data['protocol']}",
                        f"    Environment: {j.get('fingerprint') or 'unknown'}",
                        f"    Evidence: {data['evidence']}",
                        "    Metrics: " + _values(data["metrics"]),
                    ]
                )
            if not j.get("report"):
                continue
            report = json.loads(j["report"])
            reported = True
            lines.append(f"  {jid} self-reported: {report['finding']}")
            lines.append(f"    Evidence: {report['evidence']}")
            lines.append(
                "    Metrics: "
                + (_values(report["metrics"]) if report["metrics"] else "unknown")
            )
        if not reported:
            lines.append("  No structured report; metrics unknown.")
    for eid, e in state["edges"].items():
        if e.get("proposal"):
            lines.append(
                f"{eid} {e['source']} -> {e['target']} [{e['decision']}] "
                f"from {e.get('job', 'B')}: {e.get('hypothesis', e['reason'])}"
            )
            if e.get("job"):
                lines.append(
                    f"  Gain: {e['gain']} | Cost: {e['cost']} | Falsify: {e['falsification']}"
                )
    return "\n".join(lines)


def render(command: str, state: Row, history: Iterable[Row]) -> str:
    """Render a whitelisted view at one revision."""
    match command.split():
        case ["/help"]:
            return HELP
        case ["/graph"]:
            return _graph(state)
        case ["/pending"]:
            return _pending(state)
        case ["/research"]:
            return _research(state)
        case ["/compare", left, right] if left != right:
            if left not in state["visits"] or right not in state["visits"]:
                raise ValueError("Unknown visit. See /graph.")
        case _:
            raise ValueError(
                "Expected /graph, /pending, /research, /compare V1 V2 or /help."
            )

    evidence: dict[str, str] = {}
    for event in history:
        if event["seq"] > state["revision"]:
            break
        if event["kind"] in {"finished", "failed", "question"}:
            data = event["data"]
            evidence[data["job"]] = (
                data.get("answer") or data.get("error") or data.get("text", "")
            )
    lines = [_comparison(state, left, right)]
    for key in (left, right):
        visit = state["visits"][key]
        lines.extend(
            (
                f"{key} {visit['node']} [{visit['status']}] {visit['goal']}",
                f"  storage: {visit.get('storage', 'live')}",
                f"  Code: {_lineage(state, visit)}",
                f"  base: {visit['base']}  candidate: {visit.get('candidate') or '-'}",
            )
        )
        for jid, job in state["jobs"].items():
            if job["visit"] == key:
                lines.append(f"  {jid} {job['role']} [{job['status']}]")
                if job.get("report"):
                    report = json.loads(job["report"])
                    lines.extend(
                        [
                            f"    Self-reported: {report['finding']}",
                            f"    Evidence: {report['evidence']}",
                            "    Metrics: " + _values(report["metrics"]),
                        ]
                    )
                elif job.get("measurement"):
                    record = json.loads(job["measurement"])
                    lines.extend(
                        [
                            textwrap.indent(
                                evidence[jid].rpartition("HMZ_MEASURE:")[0].rstrip(),
                                "    ",
                            ),
                            f"    Protocol: {record['protocol']}",
                            f"    Evidence: {record['evidence']}",
                            "    Metrics: " + _values(record["metrics"]),
                        ]
                    )
                elif evidence.get(jid):
                    lines.extend("    " + line for line in evidence[jid].splitlines())
    return "\n".join(lines)
