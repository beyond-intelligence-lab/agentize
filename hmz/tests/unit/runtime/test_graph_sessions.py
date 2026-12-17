"""Native context ownership is independent of token telemetry."""

from unittest.mock import MagicMock

import pytest

from hmz.runtime.graph_sessions import converse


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
