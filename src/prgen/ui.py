"""Terminal output and loading indicator (Rich)."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Iterator

from rich.console import Console
from rich.text import Text


def _stderr_console() -> Console:
    return Console(stderr=True, highlight=False)


def _stdout_console() -> Console:
    # highlight=False: don't treat diff-like output as Python/etc.
    return Console(highlight=False, soft_wrap=True)


@contextmanager
def loading(
    message: str = "Generating PR summary", *, model: str | None = None
) -> Iterator[None]:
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
    """Print title/body with styled headers; body is plain text (copy/paste friendly, no box borders)."""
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
        return

    text = raw_fallback.rstrip()
    if not text:
        return

    console.print()
    console.print(
        "[bold yellow]Model output[/bold yellow] [dim](no <summary>/<body> tags)[/dim]"
    )
    console.print(Text(text))
    console.print()
