"""Terminal output and loading indicator."""

from __future__ import annotations

import sys
import threading
from contextlib import contextmanager
from typing import Iterator


@contextmanager
def loading(message: str = "Generating PR summary") -> Iterator[None]:
    """Show a spinner on stderr while the block runs (disabled if stderr is not a TTY)."""
    if not sys.stderr.isatty():
        yield
        return

    stop = threading.Event()
    frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def spin() -> None:
        i = 0
        while not stop.wait(0.09):
            ch = frames[i % len(frames)]
            sys.stderr.write(f"\r\033[2K{message}  {ch} ")
            sys.stderr.flush()
            i += 1

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=3.0)
        sys.stderr.write("\r\033[2K")
        sys.stderr.flush()


def _section_heading(label: str) -> tuple[str, str]:
    """Return (line, underline) for a visible section."""
    line = label
    underline = "─" * max(len(label), 10)
    return line, underline


def _emphasize(line: str) -> str:
    """Bold section labels on color terminals only."""
    if sys.stdout.isatty():
        return f"\033[1m{line}\033[0m"
    return line


def format_pr_stdout(title: str | None, body: str | None, raw_fallback: str) -> str:
    """Print title and body in clearly separated sections, or raw output with a banner."""
    if title is not None and body is not None:
        t_head, t_rule = _section_heading("PR title")
        b_head, b_rule = _section_heading("PR description")
        parts = [
            "",
            _emphasize(t_head),
            t_rule,
            title.strip(),
            "",
            _emphasize(b_head),
            b_rule,
            body.strip(),
            "",
        ]
        return "\n".join(parts)

    text = raw_fallback.rstrip()
    if not text:
        return ""
    head, rule = _section_heading("Model output (could not parse <summary>/<body>)")
    return "\n".join(["", _emphasize(head), rule, text, ""])
