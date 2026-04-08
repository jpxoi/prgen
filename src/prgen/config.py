"""User config path and dotenv load order."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv, set_key, unset_key

# Keys prgen may persist via `prgen config set` (avoid arbitrary file writes).
SUPPORTED_CONFIG_KEYS = frozenset(
    {
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    }
)


def config_dir() -> Path:
    """XDG-style config directory: $XDG_CONFIG_HOME/prgen or ~/.config/prgen."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "prgen"
    return Path.home() / ".config" / "prgen"


def user_env_path() -> Path:
    """Dotenv file used for machine-wide API keys (e.g. after uv tool install)."""
    return config_dir() / ".env"


def load_prgen_env() -> None:
    """Load only ~/.config/prgen/.env.

    Project or cwd `.env` files are intentionally not loaded so keys meant for an
    application repo are not used for PR generation.
    """
    user = user_env_path()
    if user.is_file():
        load_dotenv(user, override=False)


def set_user_key(key: str, value: str) -> Path:
    """Create or update ~/.config/prgen/.env with KEY=value (value may be empty)."""
    k = key.strip()
    if k not in SUPPORTED_CONFIG_KEYS:
        raise ValueError(
            f"Unsupported key {k!r}. Supported: {', '.join(sorted(SUPPORTED_CONFIG_KEYS))}"
        )
    path = user_env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    set_key(str(path), k, value)
    return path


def unset_user_key(key: str) -> Path:
    """Remove KEY from the user .env file."""
    k = key.strip()
    if k not in SUPPORTED_CONFIG_KEYS:
        raise ValueError(
            f"Unsupported key {k!r}. Supported: {', '.join(sorted(SUPPORTED_CONFIG_KEYS))}"
        )
    path = user_env_path()
    if not path.is_file():
        raise ValueError(f"No config file at {path}")
    removed, _ = unset_key(str(path), k)
    if not removed:
        raise ValueError(f"Key {k!r} not found in {path}")
    return path
