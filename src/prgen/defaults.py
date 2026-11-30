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

# Output language for the PR title and description. "en" adds nothing to the prompt.
Lang = Literal["en", "es", "fr"]
LANG_CHOICES: tuple[str, ...] = ("en", "es", "fr")
DEFAULT_LANG: Lang = "en"

# Default model per backend. None = the backend has no default:
#   ollama → you must choose a local model (--model or ollama_model);
#   codex  → use the model from ~/.codex/config.toml.
DEFAULT_MODELS: dict[Backend, str | None] = {
    "openai": "gpt-6-luna",
    # Google's alias for its current default Flash model (2 weeks' notice before it moves).
    "gemini": "gemini-flash-latest",
    "claude": "haiku",
    "codex": None,
    "ollama": None,
}


def default_models_help() -> str:
    """e.g. 'openai: gpt-6-luna, gemini: …, codex: Codex config, ollama: required'."""
    parts = []
    for backend, model in DEFAULT_MODELS.items():
        if model:
            parts.append(f"{backend}: {model}")
        elif backend == "codex":
            parts.append("codex: Codex config")
        else:
            parts.append(f"{backend}: required")
    return ", ".join(parts)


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
