"""Graph console accounting and event delivery."""

import heapq
from pathlib import Path
from unittest.mock import MagicMock, patch

from hmz.cli.graph_console import Console, Row, enqueue, estimate, remember


def test_compaction_boundary_and_totals() -> None:
    state: Row = {"memory": [], "compactions": 0, "usage": {"foreground_input": 9000}}
    assert estimate("中a") == 2
    remember(state, "中" * 8191)
    assert state["compactions"] == 0
    remember(state, "ok")
    assert state["compactions"] == 1
    assert estimate("\n".join(state["memory"])) < 8192
    assert state["memory"][-1] == "ok"
    assert state["usage"] == {"foreground_input": 9000}
    remember(state, "User: FP32", "answer", "next", "x", "y", "z" * 30000)
    assert "User: FP32" in state["memory"]


def test_priority_and_replayed_batch() -> None:
    state: Row = {"cursor": 0, "pending": []}
    events: list[Row] = [
        {"seq": 1, "kind": "finished", "data": {}},
        {"seq": 2, "kind": "failed", "data": {}},
        {"seq": 3, "kind": "question", "data": {"route": "user"}},
        {"seq": 4, "kind": "escalated", "data": {}},
    ]
    enqueue(state, events)
    enqueue(state, events)
    queue = state["pending"]
    assert [heapq.heappop(queue)[1] for _ in range(len(queue))] == [3, 4, 2, 1]


def test_idle_delivery_yields_to_foreground(tmp_path: Path) -> None:
    call = MagicMock(graph="demo", agent="other/test")
    call.client.call.return_value = {"repo": "demo", "questions": {}, "revision": 2}
    with (
        patch("hmz.cli.graph_console.places.state", return_value=tmp_path),
        patch("hmz.cli.graph_console.atomic.writes"),
        patch("hmz.cli.graph_console.time.monotonic", return_value=10) as clock,
        patch("hmz.cli.graph_console.threading.Thread") as thread,
    ):
        console = Console(call)
        call.client.call.return_value = {
            "events": [{"seq": 3, "kind": "failed", "data": {}}]
        }
        clock.return_value = 14.99
        console.tick(typing=False)
        clock.return_value = 15
        console.tick(typing=True)
        console.actions = [{"op": "pause"}]
        console.tick(typing=False)
        thread.assert_not_called()
        console.actions = []
        console.tick(typing=False)
        thread.return_value.start.assert_called_once()
        assert console.report is not None
        console.report.set_result(("abc", ""))
        console.tick(typing=True)
        call.answers.assert_not_called()
        console.tick(typing=False)
        call.answers.assert_called_once()
        assert not console.state["pending"]
        assert console.state["usage"]["background_output"] == 1
