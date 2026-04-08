from __future__ import annotations

import subprocess
from pathlib import Path


def run_git_command(args: list[str], *, cwd: Path | None = None) -> str:
    kw: dict = {"capture_output": True, "text": True, "check": True}
    if cwd is not None:
        kw["cwd"] = cwd
    result = subprocess.run(["git", *args], **kw)
    return result.stdout.strip()


def git_repo_root(path: Path) -> Path:
    """Resolve path and verify it is inside a git working tree."""
    resolved = path.resolve()
    r = subprocess.run(
        ["git", "-C", str(resolved), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        msg = (r.stderr or r.stdout or "not a git repository").strip()
        raise ValueError(f"{resolved}: {msg}")
    return Path(r.stdout.strip())


def get_diff(base: str = "origin/main", *, cwd: Path | None = None) -> str:
    return run_git_command(["diff", f"{base}...HEAD"], cwd=cwd)


def get_commits(base: str = "origin/main", *, cwd: Path | None = None) -> str:
    return run_git_command(
        [
            "log",
            "--format=<commit-message %cI>%n%s%n%n%b%n<end-of-commit-message>",
            f"{base}..HEAD",
        ],
        cwd=cwd,
    )
