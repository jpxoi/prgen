"""Backends that shell out to locally installed agent CLIs (Claude Code, Codex).

These reuse whatever login the CLI already has (e.g. a Claude or ChatGPT subscription),
so no API key is needed by prgen. The prompt goes over stdin; the CLI runs in an empty
temporary directory with tools disabled / sandboxed read-only, so it only answers text.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from prgen.defaults import Effort
from prgen.http_debug import HttpDebugLog, format_usage_line

DEFAULT_TIMEOUT_S = 600


class CliAgentError(RuntimeError):
    """The agent CLI failed or returned an unusable response."""


def cli_available(name: str) -> bool:
    return shutil.which(name) is not None


def _require(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise CliAgentError(f"`{name}` CLI not found on PATH.")
    return path


def _run(cmd: list[str], prompt: str, *, cwd: str, timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CliAgentError(f"`{cmd[0]}` timed out after {timeout}s.") from exc


def _stderr_tail(proc: subprocess.CompletedProcess, max_len: int = 500) -> str:
    text = (proc.stderr or proc.stdout or "").strip()
    return text[-max_len:] if text else f"exit code {proc.returncode}"


@dataclass
class ClaudeCliProvider:
    """`claude -p` (Claude Code) with no tools and no session persistence."""

    model: str | None = None
    effort: Effort | None = None
    debug: HttpDebugLog | None = None
    timeout: int = DEFAULT_TIMEOUT_S

    def generate(self, prompt: str) -> str:
        exe = _require("claude")
        cmd = [
            exe,
            "-p",
            "--output-format",
            "json",
            "--tools",
            "",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--strict-mcp-config",
        ]
        if self.model:
            cmd += ["--model", self.model]
        if self.effort:
            cmd += ["--effort", self.effort]

        with tempfile.TemporaryDirectory(prefix="prgen-") as tmp:
            proc = _run(cmd, prompt, cwd=tmp, timeout=self.timeout)

        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            data = None

        if not isinstance(data, dict):
            if proc.returncode != 0:
                raise CliAgentError(_stderr_tail(proc))
            return proc.stdout.strip()

        result = str(data.get("result") or "").strip()
        if data.get("is_error") or proc.returncode != 0:
            raise CliAgentError(result or _stderr_tail(proc))

        if self.debug is not None:
            usage = data.get("usage") or {}
            line = format_usage_line(
                [
                    ("input", usage.get("input_tokens")),
                    ("output", usage.get("output_tokens")),
                    ("cache_read", usage.get("cache_read_input_tokens")),
                    ("duration_ms", data.get("duration_ms")),
                ]
            )
            if line:
                self.debug.add_note(line)
        return result


@dataclass
class CodexCliProvider:
    """`codex exec` in a read-only sandbox, ephemeral session."""

    model: str | None = None
    effort: Effort | None = None
    debug: HttpDebugLog | None = None
    timeout: int = DEFAULT_TIMEOUT_S

    def generate(self, prompt: str) -> str:
        exe = _require("codex")
        with tempfile.TemporaryDirectory(prefix="prgen-") as tmp:
            out_file = Path(tmp) / "last_message.txt"
            cmd = [
                exe,
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--color",
                "never",
                "--json",
                "-o",
                str(out_file),
            ]
            if self.model:
                cmd += ["-m", self.model]
            if self.effort:
                cmd += ["-c", f'model_reasoning_effort="{self.effort}"']
            cmd.append("-")

            proc = _run(cmd, prompt, cwd=tmp, timeout=self.timeout)
            events = _codex_events(proc.stdout)
            if proc.returncode != 0:
                raise CliAgentError(_codex_failure(events) or _stderr_tail(proc))
            text = out_file.read_text(encoding="utf-8") if out_file.is_file() else ""

        if self.debug is not None:
            _record_codex_usage(self.debug, events)
        text = text.strip()
        if not text:
            raise CliAgentError("Codex returned an empty response.")
        return text


def _codex_events(stdout: str) -> list[dict]:
    """Parse `codex exec --json` JSONL; ignore lines that aren't JSON objects."""
    events: list[dict] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _codex_failure(events: list[dict]) -> str | None:
    """Message from the last turn.failed / error event, if any."""
    for event in reversed(events):
        if event.get("type") == "turn.failed":
            message = (event.get("error") or {}).get("message")
            if message:
                return str(message)
        if event.get("type") == "error" and event.get("message"):
            return str(event["message"])
    return None


def _record_codex_usage(debug: HttpDebugLog, events: list[dict]) -> None:
    usage = next(
        (e.get("usage") for e in reversed(events) if e.get("type") == "turn.completed"),
        None,
    )
    if not isinstance(usage, dict):
        return
    line = format_usage_line(
        [
            ("input", usage.get("input_tokens")),
            ("cached", usage.get("cached_input_tokens")),
            ("output", usage.get("output_tokens")),
            ("reasoning", usage.get("reasoning_output_tokens")),
        ]
    )
    if line:
        debug.add_note(line)
