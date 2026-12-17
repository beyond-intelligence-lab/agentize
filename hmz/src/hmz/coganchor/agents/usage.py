"""Provider-specific usage semantics behind a common session snapshot."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from hmz import atomic, places

if TYPE_CHECKING:
    from pathlib import Path

type Snapshot = dict[str, Any]


class UsageAdapter:
    """Normalize provider counters; unknown providers use the caller's estimates."""

    name = ""

    def path(self, ident: str) -> Path:
        """Keep provider identifiers out of filenames."""
        key = hashlib.sha256(f"{self.name}:{ident}".encode()).hexdigest()
        return places.state() / "usage" / f"{key}.json"

    def read(self, ident: str) -> Snapshot:
        """Load the latest snapshot, if one has been reported."""
        try:
            return json.loads(self.path(ident).read_bytes())
        except FileNotFoundError:
            return {}

    def update(self, previous: Snapshot, usage: Snapshot) -> Snapshot:
        """Combine one provider response with its previous snapshot."""
        raise NotImplementedError

    def record(
        self, ident: str, usage: Snapshot, context: dict[str, int], *, compact: bool
    ) -> None:
        """Persist normalized data without retaining prompts or model replies."""
        path = self.path(ident)
        path.parent.mkdir(parents=True, exist_ok=True)
        previous = self.read(ident)
        current = self.update(previous, usage)
        current.update(
            provider=self.name,
            compact=compact,
            context=context or previous.get("context", {}),
        )
        atomic.writes(path, json.dumps(current), mode=0o600)


class CopilotUsage(UsageAdapter):
    """Copilot ACP returns session totals, including for informational commands."""

    name = "Copilot"

    def update(self, previous: Snapshot, usage: Snapshot) -> Snapshot:
        counts = dict(previous.get("counts", {}))
        last = dict(previous.get("last", {}))
        for key in (
            "inputTokens",
            "outputTokens",
            "totalTokens",
            "thoughtTokens",
            "cachedReadTokens",
            "cachedWriteTokens",
        ):
            value = usage.get(key)
            if type(value) is int and value >= 0:
                before = last.get(key, 0)
                counts[key] = counts.get(key, 0) + (
                    value - before if value >= before else value
                )
                last[key] = value
        return {"counts": counts, "last": last}


ADAPTERS: dict[str, UsageAdapter] = {"Copilot": CopilotUsage()}
