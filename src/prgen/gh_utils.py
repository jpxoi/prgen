"""Create or update the GitHub pull request with the `gh` CLI."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class GhError(RuntimeError):
    """gh / git precondition failed or a gh command returned an error."""


@dataclass
class PrOptions:
    """What the user asked for with --pr and its companion flags."""

    push: bool = False
    draft: bool = False
    web: bool = False
    yes: bool = False
    reviewers: list[str] = field(default_factory=list)
    assignees: list[str] = field(default_factory=list)


@dataclass
class ExistingPr:
    number: int
    url: str
    title: str


@dataclass
class PrTarget:
    """Everything resolved before calling the model, so failures happen early."""

    head: str
    base: str
    remote: str
    needs_push: bool
    has_upstream: bool
    existing: ExistingPr | None


def _run(
    cmd: list[str], *, cwd: Path | None, stdin: str | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, check=False)


def _err(proc: subprocess.CompletedProcess) -> str:
    return (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()


def _git(args: list[str], *, cwd: Path | None) -> subprocess.CompletedProcess:
    return _run(["git", *args], cwd=cwd)


def normalize_assignee(login: str) -> str:
    """`me` is shorthand for gh's `@me`."""
    login = login.strip()
    return "@me" if login.lower() in ("me", "@me") else login


def _split_logins(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        out.extend(v.strip() for v in value.split(",") if v.strip())
    return out


def _remotes(cwd: Path | None) -> list[str]:
    proc = _git(["remote"], cwd=cwd)
    return proc.stdout.split() if proc.returncode == 0 else []


def _current_branch(cwd: Path | None) -> str:
    proc = _git(["symbolic-ref", "--short", "-q", "HEAD"], cwd=cwd)
    branch = proc.stdout.strip()
    if proc.returncode != 0 or not branch:
        raise GhError("--pr needs a checked-out branch (HEAD is detached).")
    return branch


def _base_branch(base: str, remotes: list[str], cwd: Path | None) -> tuple[str, str | None]:
    """Map a git ref like `origin/main` to (branch name for gh, remote or None)."""
    for remote in remotes:
        prefix = f"{remote}/"
        if base.startswith(prefix) and len(base) > len(prefix):
            return base[len(prefix) :], remote
    if _git(["show-ref", "--verify", "-q", f"refs/heads/{base}"], cwd=cwd).returncode == 0:
        return base, None
    raise GhError(
        f"--pr needs --base to be a branch (for example origin/main or main); got {base!r}."
    )


def _upstream(cwd: Path | None) -> tuple[bool, int]:
    """(has upstream, commits ahead of it)."""
    proc = _git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], cwd=cwd)
    if proc.returncode != 0:
        return False, 0
    ahead = _git(["rev-list", "--count", "@{u}..HEAD"], cwd=cwd)
    try:
        return True, int(ahead.stdout.strip() or "0")
    except ValueError:
        return True, 0


def find_open_pr(head: str, cwd: Path | None) -> ExistingPr | None:
    proc = _run(["gh", "pr", "view", head, "--json", "number,url,state,title"], cwd=cwd)
    if proc.returncode != 0:
        if "no pull requests found" in _err(proc).lower():
            return None
        raise GhError(f"gh pr view failed: {_err(proc)}")
    data = json.loads(proc.stdout)
    if data.get("state") != "OPEN":
        return None
    return ExistingPr(number=int(data["number"]), url=data["url"], title=data.get("title", ""))


def prepare_pr(base: str, opts: PrOptions, *, cwd: Path | None) -> PrTarget:
    """Check gh, branch, base and push state; find an existing open PR. Raises GhError."""
    if shutil.which("gh") is None:
        raise GhError("`gh` CLI not found on PATH. Install it from https://cli.github.com.")
    auth = _run(["gh", "auth", "status"], cwd=cwd)
    if auth.returncode != 0:
        raise GhError("`gh` is not logged in. Run: gh auth login")
    if opts.web and opts.reviewers:
        raise GhError("GitHub's web form can't prefill reviewers: drop --reviewer or --web.")

    remotes = _remotes(cwd)
    if not remotes:
        raise GhError("This repository has no git remote to open a pull request against.")
    head = _current_branch(cwd)
    gh_base, base_remote = _base_branch(base, remotes, cwd)
    if head == gh_base:
        raise GhError(f"You are on the base branch {head!r}; switch to a feature branch.")

    remote = base_remote or ("origin" if "origin" in remotes else remotes[0])
    has_upstream, ahead = _upstream(cwd)
    needs_push = not has_upstream or ahead > 0
    if needs_push and not opts.push:
        what = (
            "is not on the remote"
            if not has_upstream
            else f"has {ahead} unpushed commit{'s' if ahead != 1 else ''}"
        )
        hint = f"git push -u {remote} {head}" if not has_upstream else "git push"
        raise GhError(f"Branch {head!r} {what}. Push it first ({hint}) or pass --push.")

    # Look it up even without an upstream: the branch may have been pushed from elsewhere
    # (another clone, or without -u), and gh matches the PR by branch name.
    existing = find_open_pr(head, cwd)
    return PrTarget(
        head=head,
        base=gh_base,
        remote=remote,
        needs_push=needs_push,
        has_upstream=has_upstream,
        existing=existing,
    )


def push_branch(target: PrTarget, *, cwd: Path | None) -> None:
    """Push the current branch; git's own progress goes to the terminal."""
    cmd = ["git", "push"] if target.has_upstream else ["git", "push", "-u", target.remote, "HEAD"]
    proc = subprocess.run(cmd, cwd=cwd, check=False)
    if proc.returncode != 0:
        raise GhError(f"`{' '.join(cmd)}` failed (exit code {proc.returncode}).")


def create_pr(target: PrTarget, title: str, body: str, opts: PrOptions, *, cwd: Path | None) -> str:
    """Run gh pr create; returns gh's stdout (the PR URL, or empty with --web)."""
    cmd = ["gh", "pr", "create", "--base", target.base, "--head", target.head]
    cmd += ["--title", title, "--body-file", "-"]
    if opts.draft:
        cmd.append("--draft")
    reviewers = _split_logins(opts.reviewers)
    if reviewers:
        cmd += ["--reviewer", ",".join(reviewers)]
    assignees = [normalize_assignee(a) for a in _split_logins(opts.assignees)]
    if assignees:
        cmd += ["--assignee", ",".join(assignees)]
    if opts.web:
        cmd.append("--web")
    proc = _run(cmd, cwd=cwd, stdin=body)
    if proc.returncode != 0:
        raise GhError(f"gh pr create failed: {_err(proc)}")
    return proc.stdout.strip()


def update_pr(
    existing: ExistingPr, title: str, body: str, opts: PrOptions, *, cwd: Path | None
) -> str:
    """Run gh pr edit on the open PR (and open it in the browser with --web)."""
    cmd = ["gh", "pr", "edit", str(existing.number), "--title", title, "--body-file", "-"]
    reviewers = _split_logins(opts.reviewers)
    if reviewers:
        cmd += ["--add-reviewer", ",".join(reviewers)]
    assignees = [normalize_assignee(a) for a in _split_logins(opts.assignees)]
    if assignees:
        cmd += ["--add-assignee", ",".join(assignees)]
    proc = _run(cmd, cwd=cwd, stdin=body)
    if proc.returncode != 0:
        raise GhError(f"gh pr edit failed: {_err(proc)}")
    if opts.web:
        view = _run(["gh", "pr", "view", str(existing.number), "--web"], cwd=cwd)
        if view.returncode != 0:
            raise GhError(f"gh pr view --web failed: {_err(view)}")
    return existing.url
