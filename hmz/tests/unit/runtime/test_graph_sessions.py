"""Native context ownership is independent of token telemetry."""

from unittest.mock import MagicMock, patch

import pytest

from hmz.runtime.graph_sessions import converse


def test_stream_reports_only_foreground_text_and_tools() -> None:
    client = MagicMock()
    turn = client.chats.ask.return_value
    turn.done, turn.failed, turn.answer = True, "", "final"
    turn.__iter__.return_value = [
        {"type": "event", "kind": "reasoning", "text": "private"},
        {"type": "event", "kind": "text", "whose": "child", "text": "nested"},
        {"type": "event", "kind": "tool", "text": "Read docs"},
        {"type": "event", "kind": "text", "text": "part"},
        {"type": "event", "kind": "result", "text": "final"},
    ]
    progress = MagicMock()
    with patch(
        "hmz.coganchor.agents.acp.GRAPH_STREAM", "Graph console A. Stream reply text. "
    ):
        answer = converse(
            client,
            "/repo",
            "copilot/test",
            "Graph console A. hello",
            "chat",
            progress=progress,
        )
    assert answer == ("final", "chat")
    assert [call.args for call in progress.call_args_list] == [
        ("tool", "Read docs"),
        ("text", "part"),
    ]


@pytest.mark.parametrize("agent", ["copilot-rsi/gpt-6.1-sol", "codex/gpt-5"])
def test_unmetered_chat_is_reused(agent: str) -> None:
    client = MagicMock()
    chats = client.chats
    chats.start.return_value.chat = "original"
    turn = chats.follow.return_value
    turn.done, turn.failed = True, ""
    turn.wait.return_value = "answer"
    chats.ask.return_value = turn
    _, chat = converse(client, "/repo", agent, "first")
    assert converse(client, "/repo", agent, "next", chat) == ("answer", "original")
    chats.ask.assert_called_once_with("original", "next")
    chats.rest.assert_not_called()
