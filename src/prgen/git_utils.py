from __future__ import annotations

import subprocess


def run_git_command(args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def get_diff(base: str = "origin/main") -> str:
    return run_git_command(["diff", f"{base}...HEAD"])


def get_commits(base: str = "origin/main") -> str:
    return run_git_command(
        [
            "log",
            "--format=<commit-message %cI>%n%s%n%n%b%n<end-of-commit-message>",
            f"{base}..HEAD",
        ]
    )