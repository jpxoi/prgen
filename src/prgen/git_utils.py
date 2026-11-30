from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class GitRefError(ValueError):
    """Raised when a git ref cannot be resolved."""


class GitNotFoundError(RuntimeError):
    """Raised when the git executable is not available."""


def ensure_git_available() -> None:
    """Raise GitNotFoundError if `git` is not installed or not on PATH."""
    if shutil.which("git") is None:
        raise GitNotFoundError(
            "git is not installed or not on your PATH. Install Git and ensure `git` is available."
        )


def run_git_command(args: list[str], *, cwd: Path | None = None) -> str:
    kw: dict = {"capture_output": True, "text": True, "check": True}
    if cwd is not None:
        kw["cwd"] = cwd
    result = subprocess.run(["git", *args], **kw)
    return result.stdout.strip()


def verify_base_ref(base: str, *, cwd: Path | None = None) -> None:
    """Ensure `base` resolves so `git diff base...HEAD` and `git log base..HEAD` work."""
    r = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", base],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise GitRefError(
            f"Cannot resolve --base {base!r}. "
            "If you meant the remote default branch, try: git fetch origin   "
            f"or pass an existing local branch, e.g. --base main"
        )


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


# Generated dependency lockfiles: large, noisy, and the useful part (which dependency
# moved to which version) already shows up in the manifest diff (pyproject.toml,
# package.json, Cargo.toml, ...). They are left out of the diff and only listed by name.
LOCKFILE_NAMES: tuple[str, ...] = (
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "Cargo.lock",
    "go.sum",
    "Gemfile.lock",
    "composer.lock",
    "Podfile.lock",
    "pubspec.lock",
    "mix.lock",
    "flake.lock",
    "gradle.lockfile",
)

# Anchored at the repo root (`top`) so it works from subdirectories; `**/` also matches
# the root itself, so nested lockfiles (monorepos) are covered too.
_LOCKFILE_PATHSPECS = [f":(top,glob)**/{name}" for name in LOCKFILE_NAMES]
_LOCKFILE_EXCLUDES = [f":(top,glob,exclude)**/{name}" for name in LOCKFILE_NAMES]

_STATUS_WORDS = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "R": "renamed",
    "C": "copied",
    "T": "type changed",
}


def get_diff(base: str = "origin/main", *, cwd: Path | None = None) -> str:
    """Diff vs base for the whole repo (`:/`), without lockfiles."""
    return run_git_command(["diff", f"{base}...HEAD", "--", ":/", *_LOCKFILE_EXCLUDES], cwd=cwd)


def get_omitted_files(base: str = "origin/main", *, cwd: Path | None = None) -> list[str]:
    """Lockfiles changed vs base, as 'path (status)' lines, e.g. 'uv.lock (modified)'."""
    out = run_git_command(
        ["diff", "--name-status", f"{base}...HEAD", "--", *_LOCKFILE_PATHSPECS], cwd=cwd
    )
    files: list[str] = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0]:
            continue
        word = _STATUS_WORDS.get(parts[0][0], "changed")
        files.append(f"{parts[-1]} ({word})")
    return files


def get_commits(base: str = "origin/main", *, cwd: Path | None = None) -> str:
    return run_git_command(
        [
            "log",
            "--format=<commit-message %cI>%n%s%n%n%b%n<end-of-commit-message>",
            f"{base}..HEAD",
        ],
        cwd=cwd,
    )


# Where GitHub looks for a default PR template, in the order prgen checks them.
_PR_TEMPLATE_DIRS = (".github", "", "docs")
_PR_TEMPLATE_NAMES = ("pull_request_template.md", "pull_request_template.txt")
PR_TEMPLATE_MAX_CHARS = 10_000


def _find_case_insensitive(directory: Path, names: tuple[str, ...]) -> Path | None:
    if not directory.is_dir():
        return None
    wanted = {n.lower() for n in names}
    for entry in sorted(directory.iterdir()):
        if entry.is_file() and entry.name.lower() in wanted:
            return entry
    return None


def find_pr_template(*, cwd: Path | None = None) -> tuple[str, str] | None:
    """The repo's default pull request template as (relative path, text), or None.

    Checks .github/, the repo root, and docs/ (case-insensitive), like GitHub. A
    PULL_REQUEST_TEMPLATE/ folder is used only when it holds exactly one template, since
    GitHub has no default among several.
    """
    root = Path(run_git_command(["rev-parse", "--show-toplevel"], cwd=cwd))
    found: Path | None = None
    for sub in _PR_TEMPLATE_DIRS:
        found = _find_case_insensitive(root / sub, _PR_TEMPLATE_NAMES)
        if found is not None:
            break
        folder = _find_case_insensitive_dir(root / sub, "pull_request_template")
        if folder is not None:
            templates = [
                f for f in sorted(folder.iterdir()) if f.is_file() and f.suffix in (".md", ".txt")
            ]
            if len(templates) == 1:
                found = templates[0]
                break
    if found is None:
        return None
    try:
        text = found.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not text.strip():
        return None
    return str(found.relative_to(root)), text[:PR_TEMPLATE_MAX_CHARS]


def _find_case_insensitive_dir(directory: Path, name: str) -> Path | None:
    if not directory.is_dir():
        return None
    for entry in directory.iterdir():
        if entry.is_dir() and entry.name.lower() == name:
            return entry
    return None
