"""Model presets per provider and quality tier."""

from __future__ import annotations

from typing import Literal

ModelTier = Literal["default", "pro", "fast"]

# default: balanced quality (not the flagship / max-reasoning model)
# pro: strongest reasoning
# fast: Flash / Mini-class (not nano)
OPENAI_MODELS: dict[ModelTier, str] = {
    "default": "gpt-5.4-mini",
    "pro": "gpt-5.4",
    "fast": "gpt-4.1-mini",
}

GEMINI_MODELS: dict[ModelTier, str] = {
    "default": "gemini-2.5-flash",
    "pro": "gemini-2.5-pro",
    "fast": "gemini-2.5-flash-lite",
}


def model_for_tier(backend: Literal["openai", "gemini"], tier: ModelTier) -> str:
    return (OPENAI_MODELS if backend == "openai" else GEMINI_MODELS)[tier]
