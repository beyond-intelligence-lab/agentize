"""Keep candidate objects separate from the checked-out user branch."""

from __future__ import annotations

import gzip
import hashlib
import os
import stat
import subprocess
import tempfile
from pathlib import Path

from hmz import atomic

PATCH_LIMIT = 64 * 1024 * 1024

_CONTEXT_BYTES = 8192


def git(
    repo: Path, *args: str, index: Path | None = None, data: bytes | None = None
) -> str:
    """Run local Git without user hooks, inherited repository overrides or transports."""
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=HMZ",
            "-c",
            "user.email=hmz@localhost",
            "-c",
            "commit.gpgSign=false",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        input=data,
        check=False,
        env={
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_ALLOW_PROTOCOL": "",
            **({"GIT_INDEX_FILE": str(index)} if index else {}),
        },
    )
    if result.returncode:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or "Git operation failed."
        )
    return result.stdout.decode().strip()


def initialize(path: str, branch: str) -> dict[str, str]:
    """Create the graph branch without switching the user's checkout."""
    repo = Path(path)
    if not repo.is_absolute():
        raise ValueError("Use an absolute repository path.")
    repo = repo.resolve()
    repo.mkdir(exist_ok=True)
    if not any(repo.iterdir()):
        git(repo, "init", "-q")
        git(repo, "commit", "--allow-empty", "-m", "chore: initialize research")
    if git(repo, "rev-parse", "--show-toplevel") != str(repo):
        raise ValueError("Choose a Git repository root.")
    base = git(repo, "rev-parse", "--verify", "HEAD")
    git(repo, "branch", branch, base)
    return {"repo": str(repo), "base": base, "branch": branch}


def context(repo: Path, base: str, role: str) -> str:
    """Use only published context, never candidate instructions."""
    sections: list[str] = []
    for path in (f"prompts/{role}.md", "docs/memory.md"):
        if git(repo, "ls-tree", base, "--", path).startswith("100"):
            if int(git(repo, "cat-file", "-s", f"{base}:{path}")) > _CONTEXT_BYTES:
                raise ValueError(f"Graph context exceeds 8192 bytes: {path}")
            sections.append(f"{path}:\n{git(repo, 'show', f'{base}:{path}')}")
    tools = git(
        repo, "ls-tree", "-r", "--name-only", base, "--", "tools/"
    ).splitlines()[:64]
    if tools:
        sections.append("Published tools: " + ", ".join(tools))
    return "\n\n".join(sections)


def checkout(repo: Path, path: Path, commit: str) -> None:
    """Materialize a visit or verification checkout."""
    git(repo, "worktree", "add", "--detach", str(path), commit)


def snapshot(path: Path, base: str, visit: str) -> str:
    """Freeze this visit's candidate independently of future edits."""
    git(path, "add", "-A", "--", ".")
    tree = git(path, "write-tree")
    return git(
        path, "commit-tree", tree, "-p", base, "-m", f"feat: publish research {visit}"
    )


def publish(repo: Path, branch: str, base: str, commit: str) -> None:
    """Compare and swap the branch, allowing replay after a lost acknowledgement."""
    ref = f"refs/heads/{branch}"
    if f"branch {ref}" in git(repo, "worktree", "list", "--porcelain").splitlines():
        raise ValueError("The graph branch is checked out.")
    head = git(repo, "rev-parse", ref)
    if head == commit:
        return
    if head != base:
        raise ValueError("Graph baseline changed. Start a fresh visit.")
    if git(repo, "merge-base", base, commit) != base:
        raise ValueError("Candidate does not contain the shared history.")
    git(repo, "update-ref", ref, commit, base)


def _files(path: Path) -> dict[str, tuple[int, str]]:
    files: dict[str, tuple[int, str]] = {}
    for entry in path.rglob("*"):
        if entry == path / ".git":
            continue
        mode = entry.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if stat.S_ISLNK(mode):
            digest = "link:" + os.readlink(entry)  # noqa: PTH115 - preserve exact link text
        elif stat.S_ISREG(mode):
            with entry.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            raise ValueError("Special files cannot be archived.")
        files[str(entry.relative_to(path))] = (mode & 0o111, digest)
    return files


def _replay(repo: Path, base: str, patch: bytes, index: Path) -> str:
    git(repo, "read-tree", base, index=index)
    if patch:
        git(
            repo,
            "apply",
            "--cached",
            "--binary",
            "--whitespace=nowarn",
            "-",
            index=index,
            data=patch,
        )
    return git(repo, "write-tree", index=index)


def patch_usage(store: Path) -> dict[str, int]:
    """Count retained patches, including any written before a daemon interruption."""
    sizes = [p.stat().st_size for p in store.glob("*.gz")]
    return {"count": len(sizes), "bytes": sum(sizes), "limit": PATCH_LIMIT}


def archive(repo: Path, path: Path, base: str, store: Path) -> dict[str, str]:
    """Pack only reproducible file content; leave the source intact for the caller."""
    if (
        path.resolve() != path
        or not (path / ".git").is_file()
        or git(path, "rev-parse", "HEAD") != base
        or git(path, "rev-parse", "--show-toplevel") != str(path)
        or f"worktree {path}\nHEAD {base}\ndetached"
        not in git(repo, "worktree", "list", "--porcelain")
        or git(path, "ls-files", "--others", "--ignored", "--exclude-standard")
        or git(path, "ls-files", "--unmerged")
    ):
        raise ValueError(
            "Expected original detached visit without ignored files or conflicts."
        )
    store.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store) as folder:
        scratch = Path(folder)
        index = scratch / "index"
        git(path, "read-tree", base, index=index)
        git(path, "add", "-A", "--", ".", index=index)
        tree = git(path, "write-tree", index=index)
        if git(path, "write-tree") not in {
            tree,
            git(repo, "rev-parse", f"{base}^{{tree}}"),
        }:
            raise ValueError("Separate staged changes cannot be archived.")
        if any(
            row.startswith("160000 ")
            for row in git(path, "ls-files", "-s", index=index).splitlines()
        ):
            raise ValueError("Cannot archive submodules.")
        raw = scratch / "diff"
        git(
            repo,
            "diff",
            "--binary",
            "--full-index",
            "--no-renames",
            "--no-ext-diff",
            "--no-textconv",
            f"--output={raw}",
            base,
            tree,
        )
        blob = gzip.compress(raw.read_bytes(), mtime=0)
        digest = hashlib.sha256(blob).hexdigest()
        target = store / f"{digest}.gz"
        if (
            not target.exists()
            and patch_usage(store)["bytes"] + len(blob) > PATCH_LIMIT
        ):
            raise ValueError("Graph patch quota exceeded.")
        if _replay(repo, base, gzip.decompress(blob), index) != tree:
            raise ValueError("Archive failed replay.")
        copy = scratch / "copy"
        copy.mkdir()
        git(repo, "checkout-index", "--all", f"--prefix={copy}/", index=index)
        if _files(copy) != _files(path):
            raise ValueError("Cannot reproduce all visit files.")
        if not target.exists():
            atomic.writes(target, blob, mode=0o600)
        if target.read_bytes() != blob:
            raise ValueError("Archive checksum mismatch.")
    return {"tree": tree, "digest": digest, "bytes": str(len(blob))}


def restore(repo: Path, path: Path, visit: dict[str, str], store: Path) -> None:
    """Verify the object and its base before materializing the visit."""
    if path.exists() or path.resolve() != path or path.is_symlink():
        raise ValueError("Restore path already exists.")
    blob = (store / f"{visit['digest']}.gz").read_bytes()
    if hashlib.sha256(blob).hexdigest() != visit["digest"]:
        raise ValueError("Archive checksum mismatch.")
    patch = gzip.decompress(blob)
    with tempfile.TemporaryDirectory(dir=store) as folder:
        if _replay(repo, visit["base"], patch, Path(folder) / "index") != visit["tree"]:
            raise ValueError("Archive tree mismatch.")
    checkout(repo, path, visit["base"])
    if patch:
        git(
            path, "apply", "--index", "--binary", "--whitespace=nowarn", "-", data=patch
        )
