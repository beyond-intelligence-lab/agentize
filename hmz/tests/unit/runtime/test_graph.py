"""Graph projection, admission and commit-bound verdicts."""

import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from hmz.runtime.graph import Event, admit, project, verdict
from hmz.runtime.graph_pool import Pool, profile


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
