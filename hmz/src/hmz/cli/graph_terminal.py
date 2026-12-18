"""Transient terminal frames; the transcript contains only completed replies."""

from __future__ import annotations

import time
from collections import deque
from typing import Any, cast

from pydantic_core import from_json
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.spinner import Spinner
from rich.text import Text

from hmz.cli.output import colours


def preview(raw: str) -> str:
    """Expose just the JSON string in text, even while an escape is incomplete."""
    try:
        value: object = from_json(
            raw.lstrip().removeprefix("```json").lstrip(),
            allow_partial="trailing-strings",
        )
    except ValueError:
        return ""
    if not isinstance(value, dict):
        return ""
    text = cast("dict[str,object]", value).get("text")
    return text if isinstance(text, str) else ""


class Terminal:
    """A single foreground stream and the prompt below the current transcript."""

    def __init__(self, graph: str) -> None:
        self.console = Console(no_color=not colours(), highlight=False, emoji=False)
        self.graph = graph
        self.status = ""
        self.context = ""
        self.tools: deque[str] = deque(maxlen=8)
        self.calls = 0
        self.expanded = False
        self.raw = ""
        self.started = 0.0
        self.spinner = Spinner("dots", style="cyan")

    def update(self, state: dict[str, Any]) -> None:
        mode = "paused" if state["paused"] else state["run"].get("status", "idle")
        running = sum(j["status"] == "running" for j in state["jobs"].values())
        self.status = f"B: {mode}  ·  {running} active jobs"

    def progress(self, kind: str, text: str) -> None:
        if kind == "tool":
            self.calls += 1
            self.tools.append(" ".join(text.split())[:120])
        elif kind == "text":
            self.raw += text

    def _activity(self) -> Group:
        words = preview(self.raw)
        label = "Replying" if words else "Working" if self.tools else "Thinking"
        elapsed = time.monotonic() - self.started
        self.spinner.update(
            text=Text(f"A  {label}  {elapsed:.0f}s  ·  Tools: {self.calls}")
        )
        return Group(self.spinner, Text(words[-1600:]), Text(self.status, style="dim"))

    def thinking(self) -> Live:
        """Redraw at a fixed rate instead of repainting on every token."""
        self.started = time.monotonic()
        self.raw = ""
        self.tools.clear()
        self.calls = 0
        return Live(
            console=self.console,
            get_renderable=self._activity,
            refresh_per_second=6,
            transient=True,
            redirect_stdout=False,
            redirect_stderr=False,
        )

    def reply(self, text: str) -> None:
        self.console.print(Text("A", style="bold cyan"))
        self.console.print(Markdown(text, hyperlinks=False))

    def prompt(self, buffer: str, *, confirming: bool, pending: int) -> Group:
        mode = "confirm yes / no" if confirming else "ready"
        fields = [f"A: {mode}", self.status, self.graph]
        if pending:
            fields.append(f"{pending} notifications")
        if self.context:
            fields.append(self.context)
        details = Text()
        if self.tools:
            fields.insert(1, f"Tools: {self.calls} · Ctrl+T")
            if self.expanded:
                details = Text(
                    "\n".join(f"  > {name}" for name in self.tools), style="dim"
                )
        line = Text("❯ ", style="bold cyan")
        line.append(buffer, style="default")
        line.append(" ", style="reverse")
        bar = Text("  ·  ".join(fields), style="dim")
        return Group(*([details] if details else []), line, bar)

    def input_frame(self) -> Live:
        """Keep the prompt out of scrollback when the user submits a line."""
        return Live(
            console=self.console,
            auto_refresh=False,
            transient=True,
            redirect_stdout=False,
            redirect_stderr=False,
        )
