"""Default model per provider and reasoning-effort support."""

from __future__ import annotations

import re
from typing import Literal

ProviderChoice = Literal["auto", "openai", "gemini", "ollama", "claude", "codex"]
PROVIDER_CHOICES: tuple[str, ...] = ("auto", "openai", "gemini", "ollama", "claude", "codex")

Backend = Literal["openai", "gemini", "ollama", "claude", "codex"]
BACKENDS: tuple[Backend, ...] = ("openai", "gemini", "ollama", "claude", "codex")

Effort = Literal["low", "medium", "high"]
EFFORT_CHOICES: tuple[str, ...] = ("low", "medium", "high")
# Summarizing a diff is light work: low effort is faster and cheaper with little quality loss.
DEFAULT_EFFORT: Effort = "low"

# Default model per backend. None = the backend has no default:
#   ollama → you must choose a local model (--model or ollama_model);
#   codex  → use the model from ~/.codex/config.toml.
DEFAULT_MODELS: dict[Backend, str | None] = {
    "openai": "gpt-6-luna",
    "gemini": "gemini-4-hydrogen",
    "claude": "haiku",
    "codex": None,
    "ollama": None,
}

# Config key holding a per-backend model override, e.g. "claude_model".
MODEL_CONFIG_KEYS: dict[Backend, str] = {b: f"{b}_model" for b in BACKENDS}


def openai_supports_effort(model: str) -> bool:
    """Reasoning models (gpt-5+, o-series) accept reasoning.effort; chat models reject it."""
    m = model.lower()
    if "chat" in m:
        return False
    return bool(re.match(r"^(gpt-([5-9]|\d{2,})|o\d)", m))


def gemini_supports_effort(model: str) -> bool:
    """Gemini 3+ uses thinking_level; older models use thinking_budget (not mapped)."""
    m = model.lower()
    if m.endswith("-latest"):
        return True
    match = re.match(r"^gemini-(\d+)", m)
    return bool(match and int(match.group(1)) >= 3)
