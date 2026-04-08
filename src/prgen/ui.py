"""Terminal output and loading indicator (Rich)."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Iterator

from rich.console import Console
from rich.panel import Panel


def _stderr_console() -> Console:
    return Console(stderr=True, highlight=False)


def _stdout_console() -> Console:
    return Console(highlight=False, soft_wrap=True)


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
    """Print title/body in panels, or a fallback panel (plain when stdout is not a TTY)."""
    console = _stdout_console()

    if title is not None and body is not None:
        console.print()
        console.print(
            Panel(
                title.strip(),
                title="[bold]PR title[/bold]",
                title_align="left",
                border_style="green",
                padding=(0, 1),
            )
        )
        console.print(
            Panel(
                body.strip(),
                title="[bold]PR description[/bold]",
                title_align="left",
                border_style="blue",
                padding=(0, 1),
            )
        )
        console.print()
        return

    text = raw_fallback.rstrip()
    if not text:
        return

    console.print()
    console.print(
        Panel(
            text,
            title="[bold]Model output[/bold] [dim](no <summary>/<body> tags)[/dim]",
            title_align="left",
            border_style="yellow",
            padding=(0, 1),
        )
    )
    console.print()
