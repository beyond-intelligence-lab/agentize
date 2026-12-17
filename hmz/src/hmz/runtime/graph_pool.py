"""Local research job capacity and per-runner environments."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    from hmz.runtime.graph import Fields


def _device(device: str, minimum: int) -> tuple[str, str]:
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.free,driver_version",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    for line in result.stdout.splitlines():
        index, uuid, free, driver = (s.strip() for s in line.split(","))
        if device not in {index, uuid}:
            continue
        if visible is not None and not {index, uuid}.intersection(visible.split(",")):
            raise ValueError("GPU outside daemon visibility.")
        if int(free) < minimum:
            raise ValueError("Insufficient free GPU memory.")
        return uuid, driver
    raise ValueError("NVIDIA GPU unavailable.")


def _identity(root: str, relative: str) -> str:
    path = Path(root) / relative
    if not path.is_absolute() or os.pathsep in root or not path.is_file():
        raise ValueError(f"Expected absolute tool path: {path}")
    if relative.startswith("bin/") and not os.access(path, os.X_OK):
        raise ValueError(f"Tool is not executable: {path}")
    info = path.stat()
    return f"{path.resolve()}:{info.st_size}:{info.st_mtime_ns}"


def profile(params: Fields) -> Fields:
    """Resolve a resource request to a repeatable toolchain and physical GPU."""
    spec = {k: params.get(k, "") for k in ("cuda", "python", "gpu")}
    for key, default in (("cpu", "1"), ("ram", "512"), ("vram", "0")):
        value = params.get(key, default)
        if not value.isdecimal() or (key != "vram" and not int(value)):
            raise ValueError(f"Invalid {key} reservation.")
        spec[key] = str(int(value))
    if spec["gpu"]:
        spec["gpu"], spec["driver"] = _device(spec["gpu"], int(spec["vram"]))
    elif spec["cuda"] or int(spec["vram"]):
        raise ValueError("CUDA and VRAM need a GPU.")
    if spec["python"]:
        spec["interpreter"] = _identity(spec["python"], "bin/python")
    if spec["cuda"]:
        spec["compiler"] = _identity(spec["cuda"], "bin/nvcc")
        spec["cublas"] = _identity(spec["cuda"], "lib64/libcublas.so")
    spec["fingerprint"] = hashlib.sha256(
        json.dumps(spec, sort_keys=True).encode()
    ).hexdigest()
    return spec


def environment(spec: Fields) -> Fields:
    """Prepare overrides for one fresh local runner, never the parent process."""
    env = {"CUDA_VISIBLE_DEVICES": spec["gpu"], "OMP_NUM_THREADS": spec["cpu"]}
    paths: list[str] = []
    if python := spec["python"]:
        paths.append(f"{python}/bin")
        env["VIRTUAL_ENV"] = python
    if cuda := spec["cuda"]:
        paths.append(f"{cuda}/bin")
        env.update(
            CUDA_HOME=cuda,
            NVIDIA_TF32_OVERRIDE="0",
            LD_LIBRARY_PATH=os.pathsep.join(
                filter(None, [f"{cuda}/lib64", os.environ.get("LD_LIBRARY_PATH")])
            ),
        )
    if paths:
        env["PATH"] = os.pathsep.join([*paths, os.environ.get("PATH", os.defpath)])
    return env


class Pool:
    """Atomically reserve resources across graphs served by this daemon."""

    def __init__(self) -> None:
        self._held: dict[str, Fields] = {}
        self._lock = threading.Lock()

    def acquire(self, slot: str, spec: Fields) -> None:
        """Refuse drift or contention before any session starts."""
        if profile(spec) != spec:
            raise ValueError("Graph hardware or toolchain changed.")
        with self._lock:
            held = self._held.values()
            if spec["gpu"] and any(item["gpu"] == spec["gpu"] for item in held):
                raise ValueError("GPU busy.")
            if int(spec["cpu"]) + sum(int(item["cpu"]) for item in held) > (
                os.process_cpu_count() or 1
            ):
                raise ValueError("Insufficient CPU capacity.")
            memory = psutil.virtual_memory()
            requested = int(spec["ram"]) << 20
            if (
                requested > memory.available
                or requested + sum(int(item["ram"]) << 20 for item in held)
                > memory.total
            ):
                raise ValueError("Insufficient RAM.")
            self._held[slot] = spec

    def release(self, slot: str) -> None:
        """Return all resources for one completed job."""
        with self._lock:
            self._held.pop(slot, None)

    def overrides(self, slot: str) -> Fields | None:
        """Look up a newly allocated chat slot, leaving ordinary hosts untouched."""
        with self._lock:
            return environment(self._held[slot]) if slot in self._held else None


pool = Pool()
runner_env: ContextVar[dict[str, str] | None] = ContextVar("runner_env", default=None)
