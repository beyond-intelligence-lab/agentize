"""Research from CLI to a real daemon, a local Git branch and stand-in agents."""

import io
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from hmz import cli, places
from hmz.cli import beyond
from tests.integration.doubles_core import AGENT, install

pytestmark = [pytest.mark.timeout(90), pytest.mark.usefixtures("daemon")]


def test_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bwrap = shutil.which("bwrap")
    repo = install(tmp_path, monkeypatch)
    if bwrap:
        (tmp_path / "bin" / "bwrap").symlink_to(bwrap)
    fake = tmp_path / "bin" / "claude"
    fake.write_text(
        fake.read_text().replace(
            '    if said.startswith("fail: "):',
            """    if said.startswith(("hello", "check docs")):
        assert os.environ["OMP_NUM_THREADS"] == "1"
        assert os.environ["CUDA_VISIBLE_DEVICES"] == ""
    if said.startswith("ask:"):
        return "HMZ_ASK: " + said.splitlines()[0][4:]
    if said.startswith("measure"):
        proposal = dict(target="fusion",hypothesis="less traffic",gain="1 ms",
                        falsification="no change",cost="one run")
        return "HMZ_RESULT: " + json.dumps(dict(
            finding="memory bound",evidence="trace #7",metrics={"ms":12.5},
            proposals=[proposal,dict(proposal,target=" FUSION ")]))
    if said.startswith("Graph decision"):
        return "ABSTAIN" if "unknown" in said else "HMZ_ANSWER: FP32"
    if said.startswith("Graph console A"):
        if said.endswith("探索融合"):
            return json.dumps({"text":"建议先研究输入融合。","actions":[
                {"op":"explore","params":{"message":"比较两个实现","steps":3}}]})
        if said.endswith("show paths"):
            return json.dumps({"view":"/graph"})
        return json.dumps({"text":"confirm","actions":[{"op":"pause","params":{}}]})
    if said.startswith("Graph exploration"):
        view = json.loads(said.split("State:\\n")[1])
        if not view["run"]["guidance"]:
            return '{"op":"wait"}'
        if not view["queue"]:
            return '{"op":"work","params":{"visit":"V5","task":"hello"}}'
        return '{"op":"done"}'
    if said.startswith("Graph conductor") and "Choose one action" in said:
        if "extra" in said:
            return '{"op":"done"}'
        return '{"op":"visit","params":{"node":"other","goal":"extra","via":"E2"}}'
    if said.startswith("Graph conductor"):
        agent = said.split("Default agent: ")[-1].rstrip(".")
        params = {"visit":"V1", "task":"check docs", "agent":agent}
        return json.dumps({"op":"verify", "params":params})
    if said.startswith("bench "):
        commit = re.search(r"verify commit ([a-f0-9]+)", said).group(1)
        data = dict(protocol="median-v1",evidence="trace#8",metrics={"ms":int(said.split()[1])})
        if said.startswith("bench 8 mean"):
            data["protocol"] = "mean-v1"
        return "PASS " + commit + "\\nHMZ_MEASURE: " + json.dumps(data)
    if said.startswith("check docs"):
        if pathlib.Path("docs/result.md").read_text() == "working":
            return "PASS " + re.search(r"verify commit ([a-f0-9]+)", said).group(1)
        return "FAIL"
    if said.startswith("fail: "):""",
        )
    )

    def run(op: str, *args: str, refused: bool = False) -> Any:
        code = cli.main(["graph", op, "demo", *args, "--json"])
        output = capsys.readouterr()
        assert (code != 0) == refused, output
        return None if refused else json.loads(output.out)

    init = run("init", str(repo))
    spec = run("configure", "--cpu", "1", "--ram", "64")["profile"]
    work = Path(run("visit", "base", "baseline")["path"])
    run("visit", "next", "not ready", "--after", "V1", refused=True)
    run("edge", "V1", "other", "expensive", "deferred")
    run("visit", "other", "experiment", "--via", "E1", refused=True)
    run("edge", "E1", "other", "worth a try", "selected")
    stale = Path(run("visit", "other", "experiment", "--via", "E2")["path"])
    run("pause")
    run("work", "V1", AGENT, "hello", refused=True)
    run("resume")
    worker = run("work", "V1", AGENT, "hello")
    run("configure", "--cpu", "2", refused=True)
    assert run("show")["jobs"]["J1"]["fingerprint"] == spec["fingerprint"]
    assert (work / "landed.txt").read_text().startswith("hello\n")
    (work / "docs").mkdir()
    (work / "docs/result.md").write_text("bad")
    assert run("verify", "V1", AGENT, "check docs")["status"] == "rejected"
    run("publish", "V1", refused=True)
    (work / "docs/result.md").write_text("working")
    (work / "tools").mkdir()
    (work / "tools/test.py").write_text("print(42)")
    (work / "prompts").mkdir()
    (work / "prompts/work.md").write_text("worker template")
    (work / "docs/memory.md").write_text("approved knowledge")
    observer = run("observe", AGENT, "status")
    assert "rejected" in observer["answer"]
    run("direct", AGENT, "verify", "--allow", "pause", refused=True)
    conductor = run("direct", AGENT, "verify", "--allow", "verify")
    review = conductor["result"]
    assert (
        len({observer["chat"], conductor["chat"], review["chat"], worker["chat"]}) == 4
    )
    assert review["chat"] != worker["chat"]
    assert review["status"] == "verified"
    (work / "docs/result.md").write_text("changed afterwards")
    assert run("publish", "V1")["commit"] == review["candidate"]
    (stale / "docs").mkdir()
    (stale / "docs/result.md").write_text("working")
    assert run("verify", "V2", AGENT, "check docs")["status"] == "verified"
    run("publish", "V2", refused=True)
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        == init["base"]
    )
    next_visit = Path(run("visit", "base", "measure again", "--after", "V1")["path"])
    assert (next_visit / "docs/result.md").read_text() == "working"
    assert (next_visit / "tools/test.py").read_text() == "print(42)"
    (next_visit / "docs/memory.md").write_text("unpublished")
    shared = run("work", "V3", AGENT, "hello")["answer"]
    assert "worker template" in shared
    assert "approved knowledge" in shared
    assert "tools/test.py" in shared
    assert "unpublished" not in shared
    overview = run("show")
    assert overview["visits"]["V1"]["status"] == "published"
    assert "check docs" not in json.dumps(overview)
    assert overview["edges"]["E2"]["source"] == "E1"
    events = run("history")["events"]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert run("run", AGENT, "plan", "--steps", "3")["steps"] == 2
    solved = run("work", "V3", AGENT, "ask:precision")
    assert solved["reply"] == "FP32"
    assert "FP32" in run("work", "V3", AGENT, "continue")["answer"]
    blocked = run("work", "V4", AGENT, "ask:unknown")
    assert blocked["route"] == "B"
    run("answer", blocked["question"], "override", refused=True)
    run("work", "V4", AGENT, "continue", refused=True)
    run("feedback", "b-first")
    q = run("work", "V3", AGENT, "ask:unknown")
    assert q["route"] == "user"
    run("answer", q["question"], "yes")
    run("answer", q["question"], "duplicate", refused=True)
    run("feedback", "user")
    human = run("work", "V3", AGENT, "ask:precision")
    assert human["route"] == "user"
    assert run("questions")["questions"][blocked["question"]]["route"] == "B"
    run("answer", human["question"], "FP32")
    pending = run("verify", "V3", AGENT, "ask:accept baseline?")
    run("answer", pending["question"], "Check docs")
    run("work", "V3", AGENT, "edit", refused=True)
    (next_visit / "docs/result.md").write_text("changed while waiting")
    resumed = run("verify", "V3", AGENT, "check docs")
    assert resumed["candidate"] == pending["candidate"]
    assert resumed["status"] == "verified"
    edge = run("edge", "V3", "next", "candidate", "deferred")["edge"]
    run("decide", edge, "selected", "measure")
    run("visit", "next", "new path", "--via", edge)
    run("pause", "--visit", "V3")
    assert run("status")["visits"]["V5"]["held"] == "V3"
    run("work", "V5", AGENT, "hello", refused=True)
    run("resume", "--visit", "V3")
    run("explore", AGENT, "await guidance", "--steps", "5")

    def until(field: str, value: object) -> Any:
        deadline = time.monotonic() + 25
        while True:
            state = run("status")
            if state["run"].get(field) == value:
                return state
            assert time.monotonic() < deadline, state["run"]
            time.sleep(0.1)

    until("steps", 1)
    run("explore", AGENT, "duplicate", "--steps", "1", refused=True)
    run("steer", "continue V5")
    final = until("status", "done")
    assert final["nodes"]["next"] == ["V5"]
    assert [t["status"] for t in final["queue"].values()] == ["worked"]
    assert final["visits"]["V4"]["status"] == "waiting"

    def console(lines: str) -> str:
        monkeypatch.setattr("sys.stdin", io.StringIO(lines))
        assert cli.main(["graph", "console", "demo", "--agent", AGENT]) == 0
        return capsys.readouterr().out

    views = console("/help\n/graph\n/pending\n/compare V1 V3\n/compare V1 V1\n/quit\n")
    assert "/compare V1 V2" in views
    assert "E1 -> other [deferred]" in views
    assert "E2 -> other [selected]" in views
    assert f"B | {blocked['question']} V4" in views
    assert "J2 verify [rejected]" in views
    assert resumed["candidate"] in views
    assert "Error: Expected /graph" in views
    assert "Confirm:" not in views
    assert "E2 -> other [selected]" in console("show paths\n/quit\n")
    run("work", "V5", AGENT, "measure")
    proposals = [e for e in run("status")["edges"].values() if e.get("proposal")]
    assert len(proposals) == 1
    proposal = proposals[0]["edge"]
    run("visit", "fusion", "trial", "--via", proposal, refused=True)
    branch = run("edge", proposal, "child", "extend", "selected")["edge"]
    run("visit", "child", "trial", "--via", branch, refused=True)
    assert proposal in console("/pending\n/quit\n")
    run("decide", proposal, "selected", "worth testing")
    run("visit", "fusion", "trial", "--via", proposal)
    folder = Path(final["visits"]["V5"]["path"])
    (folder / ".gitignore").write_text("scratch.bin\n")
    ignored = folder / "scratch.bin"
    ignored.write_bytes(b"keep")
    run("archive", "V5", refused=True)
    assert ignored.read_bytes() == b"keep"
    ignored.unlink()
    binary = folder / "data.bin"
    binary.write_bytes(bytes(range(256)))
    store = places.state() / "graphs/demo/patches"
    store.mkdir(exist_ok=True)
    filler = store / "quota.gz"
    with filler.open("wb") as stream:
        stream.truncate(64 * 1024 * 1024)
    run("archive", "V5", refused=True)
    assert binary.read_bytes() == bytes(range(256))
    filler.unlink()
    archived = run("archive", "V5")
    assert not folder.exists()
    run("work", "V5", AGENT, "hello", refused=True)
    research = console("/research\n/quit\n")
    assert "trace #7" in research
    assert "12.5" in research
    assert "archived" in research
    patch = store / f"{archived['digest']}.gz"
    original = patch.read_bytes()
    patch.write_bytes(b"damaged")
    run("restore", "V5", refused=True)
    assert not folder.exists()
    patch.write_bytes(original)
    run("restore", "V5")
    assert binary.read_bytes() == bytes(range(256))
    assert run("archive", "V5")["digest"] == archived["digest"]
    assert "1 patches" in console("/research\n/quit\n")
    run("restore", "V5")
    parent = run("verify", "V5", AGENT, "bench 12")
    binary.write_bytes(b"later change")
    run("visit", "fusion", "missing path", "--from-job", parent["job"], refused=True)
    args = ("visit", "fusion", "fork", "--via", proposal, "--from-job")
    run(*args, worker["job"], refused=True)
    first, second = [run(*args, parent["job"]) for _ in range(2)]
    for fork in (first, second):
        assert fork["base"] == parent["candidate"] != fork["shared"]
        assert (Path(fork["path"]) / "data.bin").read_bytes() == bytes(range(256))
        run("publish", fork["visit"], refused=True)
    left, right = first["visit"], second["visit"]
    run("verify", left, AGENT, "bench 11")
    run("verify", right, AGENT, "bench 10")
    comparison = console(f"/compare {left} {right}\n/research\n/quit\n")
    assert "ms: 11 -> 10" in comparison
    assert f"V5/{parent['job']} [verified]" in comparison
    assert "trace#8" in comparison
    run("publish", left)
    run("publish", right, refused=True)
    historical = run(*args, "J2")
    assert (Path(historical["path"]) / "docs/result.md").read_text() == "bad"
    run("verify", historical["visit"], AGENT, "bench 8 mean")
    mismatch = console(f"/compare {left} {historical['visit']}\n/quit\n")
    assert "Not comparable: protocol mismatch" in mismatch
    assert "ms: 11 -> 8" not in mismatch
    run("publish", historical["visit"], refused=True)
    assert "Cancelled" in console("pause now\nno\n/quit\n")
    preview = console("探索融合\nno\n/quit\n")
    assert "等待确认" in preview
    assert "研究目标: 比较两个实现" in preview
    assert "规划步数上限: 3" in preview
    assert '"params"' not in preview
    assert "已取消" in preview
    assert not run("status")["paused"]
    accepted = console("pause now\n/graph\nyes\n/usage\n/quit\n")
    assert "foreground_input" in accepted
    assert "Scope: entire graph" in accepted
    assert "Done · Pause new work" in accepted
    assert '"paused"' not in accepted
    assert run("status")["paused"]
    assert "foreground_output" in console("/usage\n/quit\n")


def test_beyond_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "project"
    workspace = tmp_path / "experiment"
    monkeypatch.setattr("sys.stdin", io.StringIO("/quit\n"))
    assert (
        beyond.main(["--repo", str(repo), "--workspace", str(workspace), "/graph"]) == 0
    )
    binding = json.loads((workspace / ".beyond.json").read_bytes())
    name = binding["graph"]
    assert "Graph r1" in capsys.readouterr().out
    recent = places.state() / "beyond/last.json"
    before = recent.read_bytes()
    assert beyond.main(["doctor"]) == 0
    assert "Read-only sandbox: OK" in capsys.readouterr().out
    assert recent.read_bytes() == before
    assert cli.main(["graph", "pause", name]) == 0
    assert beyond.main(["--resume", "missing"]) == 1
    assert beyond.main(["--workspace", str(workspace), "--repo", str(tmp_path)]) == 1
    for args in (["--resume"], ["--resume", name], ["--workspace", str(workspace)]):
        assert beyond.main(args) == 0
        output = capsys.readouterr().out
        assert name in output
        assert "paused" in output
    monkeypatch.chdir(repo)
    assert beyond.main([]) == 0
    default = capsys.readouterr().out
    assert name not in default
    assert beyond.main([]) == 0
    assert capsys.readouterr().out == default


def test_existing_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "existing"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    original = repo / "original"
    original.write_text("committed")
    subprocess.run(["git", "add", "original"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=test@example.org",
            "-c",
            "user.name=test",
            "commit",
            "-qm",
            "test: baseline",
        ],
        cwd=repo,
        check=True,
    )
    original.write_text("private changes")
    assert cli.main(["graph", "init", "existing", str(repo), "--json"]) == 0
    capsys.readouterr()
    assert cli.main(["graph", "visit", "existing", "N", "goal", "--json"]) == 0
    checkout = Path(json.loads(capsys.readouterr().out)["path"])
    assert (checkout / "original").read_text() == "committed"
    assert original.read_text() == "private changes"
