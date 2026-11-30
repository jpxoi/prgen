"""Model presets per provider: default (efficient) vs pro (strongest)."""

from __future__ import annotations

from typing import Literal

ModelTier = Literal["default", "pro"]
ProviderChoice = Literal["auto", "openai", "gemini", "ollama", "claude", "codex"]
PROVIDER_CHOICES: tuple[str, ...] = ("auto", "openai", "gemini", "ollama", "claude", "codex")

OPENAI_MODELS: dict[ModelTier, str] = {
    "default": "gpt-5-mini",
    "pro": "gpt-5.4",
}

# Default: gemini-3-flash-preview (standard Flash). For lower cost/latency use
# gemini-3.1-flash-lite-preview instead.
GEMINI_MODELS: dict[ModelTier, str] = {
    "default": "gemini-3-flash-preview",
    "pro": "gemini-3.1-pro-preview",
}


# Claude Code CLI model aliases (resolved by `claude --model`).
CLAUDE_CLI_MODELS: dict[ModelTier, str] = {
    "default": "sonnet",
    "pro": "opus",
}


def model_for_tier(backend: Literal["openai", "gemini"], tier: ModelTier) -> str:
    return (OPENAI_MODELS if backend == "openai" else GEMINI_MODELS)[tier]
