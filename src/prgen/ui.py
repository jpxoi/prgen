"""Terminal output, loading indicator, and macOS clipboard."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import threading
from contextlib import contextmanager
from typing import Iterator


def _term_width() -> int:
    try:
        return max(40, min(shutil.get_terminal_size((80, 24)).columns, 96))
    except OSError:
        return 72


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


def format_pr_stdout(title: str | None, body: str | None, raw_fallback: str) -> str:
    """Pretty-print for the terminal (title/body or raw model output)."""
    if title is not None and body is not None:
        w = _term_width()
        rule = "─" * w
        bold_on, bold_off = ("\033[1m", "\033[0m") if sys.stdout.isatty() else ("", "")
        parts = [
            "",
            f"  {bold_on}TITLE{bold_off}",
            f"  {rule}",
            "",
            title,
            "",
            f"  {bold_on}BODY{bold_off}",
            f"  {rule}",
            "",
            body,
            "",
        ]
        return "\n".join(parts)
    text = raw_fallback.rstrip()
    if not text:
        return ""
    return f"\n{text}\n"


def clipboard_payload(title: str | None, body: str | None, raw_fallback: str) -> str:
    """Plain text for pasting (e.g. GitHub: first line/block as title, rest as description)."""
    if title is not None and body is not None:
        return f"{title}\n\n{body}"
    return raw_fallback


def copy_to_clipboard_macos(text: str) -> None:
    """Copy UTF-8 text using pbcopy (macOS)."""
    if platform.system() != "Darwin":
        raise OSError("Clipboard copy is only supported on macOS.")
    subprocess.run(["pbcopy"], input=text, text=True, check=True)
