"""Graph projection, admission and commit-bound verdicts."""

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from hmz.runtime.graph import Event, admit, overview, project, verdict
from hmz.runtime.graph_pool import Pool, profile
from hmz.runtime.graph_research import measurement_fields, report_fields


def test_measurement_must_be_one_complete_final_record() -> None:
    assert measurement_fields("PASS abc\nordinary review") == {}
    marker = 'HMZ_MEASURE: {"protocol":"v1","metrics":{"ms":2},"evidence":"trace"}'
    for item in (
        marker + "\n" + marker,
        marker + "\nextra",
        marker.replace("2", "NaN"),
    ):
        with pytest.raises(ValueError, match=r"measurement|validation error"):
            measurement_fields("PASS abc\n" + item)


def test_research_reports_are_bounded_and_deduplicated() -> None:
    job = {"visit": "V1", "job": "J2"}
    proposals = [
        {
            "target": t,
            "hypothesis": "traffic",
            "gain": "1ms",
            "cost": "1 run",
            "falsification": "slower",
        }
        for t in ("fusion", " FUSION ", "split", "batch")
    ]
    report = {
        "finding": "slow",
        "evidence": "trace",
        "metrics": {"ms": 0},
        "proposals": proposals,
    }
    edges = {"E1": {"source": "V1", "target": "split"}}
    result = report_fields("HMZ_RESULT: " + json.dumps(report), job, edges)
    assert json.loads(result["report"])["metrics"] == {"ms": 0}
    assert [
        (e["edge"], e["target"], e["decision"]) for e in json.loads(result["proposals"])
    ] == [("E2", "fusion", "deferred"), ("E3", "batch", "deferred")]
    for invalid in (
        {"proposals": [*proposals, proposals[0]]},
        {"evidence": "  "},
        {"metrics": {"ms": float("inf")}},
        {"metrics": {"ms": True}},
    ):
        with pytest.raises(ValueError, match="validation error"):
            report_fields(
                "HMZ_RESULT: " + json.dumps({**report, **invalid}), job, edges
            )


def test_exclusive_gpu_and_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    pool = Pool()
    nvcc = tmp_path / "bin/nvcc"
    nvcc.parent.mkdir()
    nvcc.touch(mode=0o755)
    lib = tmp_path / "lib64/libcublas.so"
    lib.parent.mkdir()
    lib.touch()
    result = subprocess.CompletedProcess(["nvidia-smi"], 0, "0, GPU-x, 1024, 535")
    with patch("subprocess.run", return_value=result):
        spec = profile({"gpu": "0", "cuda": str(tmp_path), "ram": "1"})
        with pytest.raises(ValueError, match="free GPU"):
            profile({"gpu": "0", "vram": "2048"})
        pool.acquire("work", spec)
        env = pool.overrides("work")
        assert env
        assert env["CUDA_VISIBLE_DEVICES"] == "GPU-x"
        assert env["NVIDIA_TF32_OVERRIDE"] == "0"
        assert "CUDA_VISIBLE_DEVICES" not in os.environ
        with pytest.raises(ValueError, match="GPU busy"):
            pool.acquire("other", profile({"gpu": "GPU-x", "ram": "1"}))
        pool.release("work")
        pool.acquire("verify", spec)
        pool.release("verify")
        lib.write_text("updated")
        with pytest.raises(ValueError, match="changed"):
            pool.acquire("retry", spec)


def test_nested_branch_holds_and_interrupted_queue() -> None:
    events: list[Event] = []

    def record(kind: str, **data: str) -> None:
        events.append({"seq": len(events) + 1, "kind": kind, "data": data})

    record("init")
    record("visit", visit="V1", node="N")
    record("edge", edge="E1", source="V1", decision="deferred")
    record("edge", edge="E2", source="E1", decision="selected")
    record("visit", visit="V2", node="N", via="E2")
    record("pause", visit="V1")
    assert project(events)["visits"]["V2"]["held"] == "V1"
    record("pause", visit="V2")
    record("resume", visit="V1")
    assert project(events)["visits"]["V2"]["held"] == "V2"
    record("explore", run="R8", status="running")
    record("queued", id="T9", visit="V2")
    state = overview(events, project(events), live=False)
    assert state["nodes"] == {"N": ["V1", "V2"]}
    assert state["run"]["status"] == state["queue"]["T9"]["status"] == "interrupted"


def test_concurrency_and_replay() -> None:
    events: list[Event] = [
        {"seq": 1, "kind": "init", "data": {}},
        {"seq": 2, "kind": "visit", "data": {"visit": "V1"}},
        {"seq": 3, "kind": "visit", "data": {"visit": "V2"}},
        {
            "seq": 4,
            "kind": "started",
            "data": {
                "job": "J1",
                "role": "work",
                "visit": "V1",
                "lock": "gpu",
                "candidate": "",
            },
        },
    ]
    active = project(events)
    assert admit(active, "V1", "work", "cpu")["visit"] == "V1"
    with pytest.raises(ValueError, match="busy"):
        admit(active, "V2", "work", "gpu")
    with pytest.raises(ValueError, match="exclusive"):
        admit(active, "V1", "verify", "")
    events.append(
        {"seq": 5, "kind": "failed", "data": {"job": "J1", "status": "failed"}}
    )
    assert admit(project(events), "V2", "work", "gpu")["visit"] == "V2"
    assert active["jobs"]["J1"]["status"] == "running"
    with pytest.raises(ValueError, match="Incomplete"):
        project(events[1:])


@pytest.mark.parametrize(
    "reply", ["", "PASS", "PASS old", "FAIL\nPASS new", "PASS new-ish"]
)
def test_no_implicit_acceptance(reply: str) -> None:
    assert verdict("new", reply) == "rejected"
    assert verdict("new", "PASS new\nproof") == "verified"
