"""Keep candidate objects separate from the checked-out user branch."""

from __future__ import annotations

import subprocess
from pathlib import Path

_CONTEXT_BYTES = 8192


def git(repo: Path, *args: str) -> str:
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
        text=True,
        check=False,
        env={
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_ALLOW_PROTOCOL": "",
        },
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Git operation failed.")
    return result.stdout.strip()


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
    git(repo, "update-ref", ref, commit, base)
