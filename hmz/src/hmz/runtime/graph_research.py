"""Bounded worker reports. A proposal is not permission to traverse."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

if TYPE_CHECKING:
    from hmz.runtime.graph import Fields

type Text = Annotated[
    str, StringConstraints(min_length=1, max_length=1024, pattern=r"\S")
]
type Metric = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
]


class Proposal(BaseModel):
    """One falsifiable direction, not an executable action."""

    model_config = ConfigDict(extra="forbid", strict=True)
    target: Text
    hypothesis: Text
    gain: Text
    falsification: Text
    cost: Text


class Measurement(BaseModel):
    """A verification session's observations, never an automatic verdict."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    protocol: Text
    evidence: Text
    metrics: dict[Metric, int | float] = Field(min_length=1, max_length=32)


def measurement_fields(answer: str) -> Fields:
    """Accept one optional final line without rewriting the verdict line."""
    lines = answer.rstrip().splitlines()
    markers = [line for line in lines if line.startswith("HMZ_MEASURE:")]
    if not markers:
        return {}
    if len(lines) == 1 or markers != [lines[-1]]:
        raise ValueError("Expected one final measurement.")
    record = Measurement.model_validate_json(
        lines[-1].removeprefix("HMZ_MEASURE:").strip()
    )
    return {"measurement": record.model_dump_json()}


class Report(BaseModel):
    """Unverified claims and the evidence offered for them."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    finding: Text
    evidence: Text
    metrics: dict[Metric, int | float] = Field(max_length=32)
    proposals: list[Proposal] = Field(max_length=4)


def normalized(target: str) -> str:
    """Ignore case and whitespace variations when identifying duplicate paths."""
    return " ".join(target.casefold().split())


def report_fields(answer: str, job: Fields, edges: dict[str, Fields]) -> Fields:
    """Freeze IDs alongside the job result so replay never needs a second write."""
    report = Report.model_validate_json(answer.removeprefix("HMZ_RESULT:").strip())
    seen = {
        normalized(e["target"]) for e in edges.values() if e["source"] == job["visit"]
    }
    proposals: list[Fields] = []
    for proposal in report.proposals:
        key = normalized(proposal.target)
        if key in seen:
            continue
        seen.add(key)
        proposals.append(
            {
                **proposal.model_dump(),
                "source": job["visit"],
                "job": job["job"],
                "by": "worker",
                "edge": f"E{len(edges) + len(proposals) + 1}",
                "decision": "deferred",
                "reason": proposal.hypothesis,
                "proposal": "worker",
            }
        )
    return {
        "report": report.model_dump_json(exclude={"proposals"}),
        "proposals": json.dumps(proposals, ensure_ascii=False),
    }
