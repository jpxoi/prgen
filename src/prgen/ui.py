"""Terminal output and loading indicator (Rich)."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
    TransferSpeedColumn,
)
from rich.text import Text

from prgen.about import AUTHOR, REPO_URL, package_version


class OllamaPullAbortedError(RuntimeError):
    """Raised when the user cancels an Ollama model download."""


def _stderr_console() -> Console:
    return Console(stderr=True, highlight=False)


def _stdout_console() -> Console:
    # highlight=False: don't treat diff-like output as Python/etc.
    return Console(highlight=False, soft_wrap=True)


def _ollama_pull_plain(model: str) -> None:
    """Minimal stderr lines when stderr is not a TTY."""
    from ollama import pull

    print(
        f"prgen: pulling Ollama model {model!r} (first download can be large; Ctrl+C to abort)…",
        file=sys.stderr,
        flush=True,
    )
    last_status = ""
    try:
        for prog in pull(model, stream=True):
            st = getattr(prog, "status", None) or ""
            if st and st != last_status:
                last_status = st
                print(f"prgen: ollama: {st}", file=sys.stderr, flush=True)
    except KeyboardInterrupt as exc:
        raise OllamaPullAbortedError("model pull aborted by user") from exc


def ollama_pull_with_ui(model: str) -> None:
    """
    Pull an Ollama model with a Rich panel + progress bar on stderr.
    Falls back to plain lines when stderr is not a TTY.
    """
    from ollama import pull

    if not sys.stderr.isatty():
        _ollama_pull_plain(model)
        return

    console = Console(stderr=True, highlight=False)
    safe = escape(model)

    console.print()
    console.print(
        Panel(
            f"[bold]Downloading[/bold] [cyan]{safe}[/cyan]\n"
            "[dim]First run can download several GB. Press Ctrl+C to cancel.[/dim]",
            title="[bold]Ollama[/bold]",
            border_style="cyan",
            padding=(0, 1),
        )
    )
    console.print()

    try:
        with Progress(
            SpinnerColumn(spinner_name="dots2", style="cyan", speed=0.9),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=40, complete_style="cyan", finished_style="green"),
            DownloadColumn(binary_units=True),
            TransferSpeedColumn(),
            TimeElapsedColumn(),
            console=console,
            expand=True,
            transient=False,
        ) as progress:
            task_id = progress.add_task("…", total=None)
            for prog in pull(model, stream=True):
                status = (getattr(prog, "status", None) or "").strip()
                digest = getattr(prog, "digest", None)
                completed = getattr(prog, "completed", None)
                total = getattr(prog, "total", None)

                if status:
                    line = status[:100] + ("…" if len(status) > 100 else "")
                elif digest:
                    line = f"digest {digest[:16]}…" if len(digest) > 16 else f"digest {digest}"
                else:
                    line = "…"

                if total is not None and total > 0:
                    done = min(max(int(completed or 0), 0), total)
                    progress.update(
                        task_id,
                        total=total,
                        completed=done,
                        description=escape(line),
                    )
                else:
                    progress.update(
                        task_id,
                        description=f"[cyan]{safe}[/cyan] — {escape(line)}",
                    )
    except KeyboardInterrupt as exc:
        raise OllamaPullAbortedError("model pull aborted by user") from exc

    console.print("[green]Done[/green] [dim]— model available locally.[/dim]\n")


def _print_generation_credit(console: Console) -> None:
    """Footer after model output: tool version + author (distinct from PR body for copy/paste)."""
    v = package_version()
    console.print(
        "[dim]—[/dim] [dim]Generated with[/dim] [bold cyan]prgen[/bold cyan] "
        f"[dim]v{v}[/dim] [dim]·[/dim] [dim]{AUTHOR}[/dim]"
    )
    console.print(f"[dim]{REPO_URL}[/dim]")


@contextmanager
def loading(message: str = "Generating PR summary", *, model: str | None = None) -> Iterator[None]:
    """Show a Rich spinner on stderr while the block runs (no-op if stderr is not a TTY)."""
    if not sys.stderr.isatty():
        yield
        return

    console = _stderr_console()
    label = f"[bold cyan]{message}[/bold cyan]"
    if model:
        label += f"  [dim]{model}[/dim]"

    with console.status(
        label,
        spinner="dots2",
        spinner_style="cyan",
        speed=0.9,
    ):
        yield


def print_pr_summary(
    title: str | None,
    body: str | None,
    raw_fallback: str,
) -> None:
    """
    Print title/body with styled headers; body is plain text (copy/paste friendly, no box borders).
    """
    console = _stdout_console()

    if title is not None and body is not None:
        console.print()
        console.print("[bold green]PR title[/bold green]")
        # Text: no Rich markup parsing in model output (brackets, markdown).
        console.print(Text(title.strip()))
        console.print()
        console.print("[bold blue]PR description[/bold blue]")
        console.print(Text(body.strip()))
        console.print()
        _print_generation_credit(console)
        console.print()
        return

    text = raw_fallback.rstrip()
    if not text:
        return

    console.print()
    console.print("[bold yellow]Model output[/bold yellow] [dim](no <summary>/<body> tags)[/dim]")
    console.print(Text(text))
    console.print()
    _print_generation_credit(console)
    console.print()
