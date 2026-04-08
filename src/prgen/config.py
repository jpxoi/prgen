"""User config: JSON file under XDG config dir."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

# Keys prgen may persist via `prgen config set` (avoid arbitrary file writes).
SUPPORTED_CONFIG_KEYS = frozenset(
    {
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
    }
)

CONFIG_FILENAME = "config.json"


def config_dir() -> Path:
    """XDG-style config directory: $XDG_CONFIG_HOME/prgen or ~/.config/prgen."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "prgen"
    return Path.home() / ".config" / "prgen"


def user_config_path() -> Path:
    """Machine-wide API key file (JSON)."""
    return config_dir() / CONFIG_FILENAME


def _parse_legacy_dotenv(content: str) -> dict[str, str]:
    """Minimal KEY=value parser (no python-dotenv)."""
    out: dict[str, str] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1].replace('\\"', '"')
        elif val.startswith("'") and val.endswith("'"):
            val = val[1:-1]
        if key in SUPPORTED_CONFIG_KEYS:
            out[key] = val
    return out


def _maybe_migrate_legacy_dotenv() -> None:
    """If config.json is missing but ~/.config/prgen/.env exists, import then remove .env."""
    path = user_config_path()
    if path.is_file():
        return
    legacy = config_dir() / ".env"
    if not legacy.is_file():
        return
    try:
        data = _parse_legacy_dotenv(legacy.read_text(encoding="utf-8"))
    except OSError:
        return
    if not data:
        return
    _atomic_write_json(path, data)
    try:
        legacy.unlink()
    except OSError:
        pass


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


def _read_config_file() -> dict[str, str]:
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
    out: dict[str, str] = {}
    for k, v in raw.items():
        if k not in SUPPORTED_CONFIG_KEYS or v is None:
            continue
        if isinstance(v, str):
            out[k] = v
    return out


def load_prgen_env() -> None:
    """Merge keys from config.json into os.environ (setdefault only).

    Does not load repository or cwd `.env` files. Migrates a legacy `~/.config/prgen/.env`
    into `config.json` once if present.
    """
    _maybe_migrate_legacy_dotenv()
    data = _read_config_file()
    for key, value in data.items():
        os.environ.setdefault(key, value)


def set_user_key(key: str, value: str) -> Path:
    """Set KEY in config.json (creates or updates)."""
    k = key.strip()
    if k not in SUPPORTED_CONFIG_KEYS:
        raise ValueError(
            f"Unsupported key {k!r}. Supported: {', '.join(sorted(SUPPORTED_CONFIG_KEYS))}"
        )
    path = user_config_path()
    data = _read_config_file()
    data[k] = value
    # Keep only supported keys
    clean = {x: data[x] for x in SUPPORTED_CONFIG_KEYS if x in data}
    _atomic_write_json(path, clean)
    return path


def unset_user_key(key: str) -> Path:
    """Remove KEY from config.json."""
    k = key.strip()
    if k not in SUPPORTED_CONFIG_KEYS:
        raise ValueError(
            f"Unsupported key {k!r}. Supported: {', '.join(sorted(SUPPORTED_CONFIG_KEYS))}"
        )
    path = user_config_path()
    if not path.is_file():
        raise ValueError(f"No config file: {path}")
    data = _read_config_file()
    if k not in data:
        raise ValueError(f"Key {k!r} not found in {path}")
    del data[k]
    if data:
        _atomic_write_json(path, data)
    else:
        try:
            path.unlink()
        except OSError:
            pass
    return path
