"""User config: JSON file under XDG config dir."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast, get_args
from urllib.parse import urlparse

from prgen.defaults import (
    EFFORT_CHOICES,
    LANG_CHOICES,
    MODEL_CONFIG_KEYS,
    PROVIDER_CHOICES,
    Backend,
    Effort,
    Lang,
    ProviderChoice,
)

# Secrets merged into os.environ via load_prgen_env (setdefault only).
SECRET_KEYS = frozenset(
    {
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
    }
)

# Non-secret env merged via load_prgen_env (Ollama HTTP client reads OLLAMA_HOST).
ENV_KEYS = frozenset({"OLLAMA_HOST"})

# Optional CLI defaults (same JSON file).
MODEL_KEYS = frozenset(MODEL_CONFIG_KEYS.values())
SETTINGS_KEYS = frozenset({"base", "provider", "effort", "lang", "context"}) | MODEL_KEYS
# Unknown keys (e.g. "tier" from prgen < 0.5) are ignored when read and dropped on the next write.

PERSISTED_KEYS = SECRET_KEYS | ENV_KEYS | SETTINGS_KEYS

PersistedConfigKey = Literal[
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
    "OLLAMA_HOST",
    "base",
    "provider",
    "effort",
    "lang",
    "context",
    "openai_model",
    "gemini_model",
    "ollama_model",
    "claude_model",
    "codex_model",
]
assert frozenset(get_args(PersistedConfigKey)) == PERSISTED_KEYS

CONFIG_FILENAME = "config.json"


def config_dir() -> Path:
    """XDG-style config directory: $XDG_CONFIG_HOME/prgen or ~/.config/prgen."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "prgen"
    return Path.home() / ".config" / "prgen"


def user_config_path() -> Path:
    """Machine-wide config file (JSON)."""
    return config_dir() / CONFIG_FILENAME


def _atomic_write_json(path: Path, data: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _normalize_raw_dict(raw: dict) -> dict[str, str]:
    """Coerce JSON object to string values; skip non-scalars."""
    out: dict[str, str] = {}
    for k, v in raw.items():
        if not isinstance(k, str):
            continue
        if v is None:
            continue
        if isinstance(v, str):
            out[k] = v
        elif isinstance(v, bool):
            out[k] = str(v).lower()
        elif isinstance(v, int | float):
            out[k] = str(v)
    return out


def _validate_ollama_host(value: str, *, path_hint: Path | None = None) -> None:
    loc = f" in {path_hint}" if path_hint else ""
    host = value.strip()
    if not host:
        raise ValueError(f"config key 'OLLAMA_HOST' must be non-empty if set{loc}")

    parsed = urlparse(host)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"config key 'OLLAMA_HOST' must use http or https{loc}; got {host!r}")
    if not parsed.hostname:
        raise ValueError(f"config key 'OLLAMA_HOST' must include a host{loc}; got {host!r}")
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(
            f"config key 'OLLAMA_HOST' has an invalid port{loc}; got {host!r}"
        ) from exc


def validate_persisted_config(data: dict[str, str], *, path_hint: Path | None = None) -> None:
    """Raise ValueError if base/provider/effort/model keys are present but invalid."""
    loc = f" in {path_hint}" if path_hint else ""
    if "base" in data and not data["base"].strip():
        raise ValueError(f"config key 'base' must be non-empty{loc}")
    if "provider" in data:
        p = data["provider"]
        if p not in PROVIDER_CHOICES:
            raise ValueError(
                f"config key 'provider' must be one of {', '.join(PROVIDER_CHOICES)}{loc}; "
                f"got {p!r}"
            )
    if "effort" in data:
        e = data["effort"]
        if e not in EFFORT_CHOICES:
            raise ValueError(
                f"config key 'effort' must be one of {', '.join(EFFORT_CHOICES)}{loc}; got {e!r}"
            )
    if "lang" in data:
        lang = data["lang"]
        if lang not in LANG_CHOICES:
            raise ValueError(
                f"config key 'lang' must be one of {', '.join(LANG_CHOICES)}{loc}; got {lang!r}"
            )
    for key in MODEL_KEYS:
        if key in data and not data[key].strip():
            raise ValueError(f"config key {key!r} must be non-empty if set{loc}")
    if "OLLAMA_HOST" in data:
        _validate_ollama_host(data["OLLAMA_HOST"], path_hint=path_hint)


def _read_raw_config() -> dict[str, str]:
    path = user_config_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in {path}: {exc}. Fix or remove the file and run prgen config."
        ) from exc
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    out = _normalize_raw_dict(raw)
    validate_persisted_config(out, path_hint=path)
    return out


def read_persisted_config() -> dict[str, str]:
    """Load validated config.json; empty dict if the file is missing."""
    return _read_raw_config()


def load_prgen_env() -> None:
    """Merge secrets and env keys from config.json into os.environ (setdefault only)."""
    data = _read_raw_config()
    for key in SECRET_KEYS | ENV_KEYS:
        if key in data:
            os.environ.setdefault(key, data[key])


DISPLAY_KEY_ORDER: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
    "OLLAMA_HOST",
    "base",
    "provider",
    "effort",
    "lang",
    "context",
    "openai_model",
    "gemini_model",
    "ollama_model",
    "claude_model",
    "codex_model",
)


def public_config_rows() -> list[tuple[str, str, bool]]:
    """Safe rows for printing: (key, display_value, is_secret).

    Secrets are never echoed; value is \"set\" or \"unset\".
    """
    data = _read_raw_config()
    rows: list[tuple[str, str, bool]] = []
    for key in DISPLAY_KEY_ORDER:
        if key in MODEL_KEYS and not (data.get(key) or "").strip():
            continue  # five per-provider model keys: list only the ones that are set
        is_secret = key in SECRET_KEYS
        if is_secret:
            raw = data.get(key, "")
            disp = "set" if (isinstance(raw, str) and raw.strip()) else "unset"
        elif key in ENV_KEYS:
            raw = data.get(key, "")
            disp = str(raw).strip() if (isinstance(raw, str) and raw.strip()) else "unset"
        else:
            raw = data.get(key)
            if raw is None or not str(raw).strip():
                disp = "unset"
            else:
                disp = str(raw).strip()
        rows.append((key, disp, is_secret))
    return rows


@dataclass
class CliDefaults:
    """Optional CLI defaults from config.json (used when the matching flag is omitted)."""

    base: str | None = None
    provider: ProviderChoice | None = None
    effort: Effort | None = None
    lang: Lang | None = None
    context: str | None = None
    models: dict[Backend, str] = field(default_factory=dict)


def read_cli_defaults_from_config() -> CliDefaults:
    data = _read_raw_config()
    out = CliDefaults()
    if (data.get("base") or "").strip():
        out.base = data["base"].strip()
    if "provider" in data:
        out.provider = cast(ProviderChoice, data["provider"])
    if "effort" in data:
        out.effort = cast(Effort, data["effort"])
    if "lang" in data:
        out.lang = cast(Lang, data["lang"])
    if (data.get("context") or "").strip():
        out.context = data["context"].strip()
    for backend, key in MODEL_CONFIG_KEYS.items():
        if (data.get(key) or "").strip():
            out.models[backend] = data[key].strip()
    return out


def set_user_key(key: str, value: str) -> Path:
    """Set KEY in config.json (creates or updates)."""
    k = key.strip()
    if k not in PERSISTED_KEYS:
        raise ValueError(f"Unsupported key {k!r}. Supported: {', '.join(sorted(PERSISTED_KEYS))}")
    path = user_config_path()
    data = _read_raw_config()
    data[k] = value.strip()
    clean = {k2: v2 for k2, v2 in data.items() if k2 in PERSISTED_KEYS}
    validate_persisted_config(clean, path_hint=path)
    _atomic_write_json(path, clean)
    return path


def unset_user_key(key: str) -> Path:
    """Remove KEY from config.json."""
    k = key.strip()
    if k not in PERSISTED_KEYS:
        raise ValueError(f"Unsupported key {k!r}. Supported: {', '.join(sorted(PERSISTED_KEYS))}")
    path = user_config_path()
    if not path.is_file():
        raise ValueError(f"No config file: {path}")
    data = _read_raw_config()
    if k not in data:
        raise ValueError(f"Key {k!r} not found in {path}")
    del data[k]
    clean = {k2: v2 for k2, v2 in data.items() if k2 in PERSISTED_KEYS}
    if clean:
        validate_persisted_config(clean, path_hint=path)
        _atomic_write_json(path, clean)
    else:
        try:
            path.unlink()
        except OSError:
            pass
    return path
