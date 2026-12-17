"""Cumulative ACP counters are not per-request deltas."""

from hmz.coganchor.agents.usage import CopilotUsage


def test_counters_survive_commands_and_resets() -> None:
    adapter = CopilotUsage()
    state = adapter.update({}, {"inputTokens": 15110, "outputTokens": 5})
    counts = {"inputTokens": 30264, "outputTokens": 10}
    state = adapter.update(state, counts)
    assert adapter.update(state, counts)["counts"] == counts
    assert adapter.update(state, {})["counts"] == counts
    assert adapter.update(state, {"inputTokens": 7})["counts"] == {
        "inputTokens": 30271,
        "outputTokens": 10,
    }
