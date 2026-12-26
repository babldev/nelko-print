"""User configuration persistence (~/.config/nelko-print/config.json)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def get_config_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "nelko-print" / "config.json"


def load_config() -> dict[str, Any]:
    path = get_config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(updates: dict[str, Any]) -> Path:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    current = load_config()
    current.update({k: v for k, v in updates.items() if v is not None})
    path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return path


def resolve_mac(cli_mac: str | None) -> str | None:
    if cli_mac:
        return cli_mac.strip().upper()
    env_mac = os.environ.get("NELKO_MAC")
    if env_mac:
        return env_mac.strip().upper()
    cfg = load_config()
    mac = cfg.get("mac")
    return str(mac).strip().upper() if mac else None


def resolve_channel(cli_channel: int | None) -> int:
    if cli_channel is not None:
        return cli_channel
    env_ch = os.environ.get("NELKO_CHANNEL")
    if env_ch and env_ch.isdigit():
        return int(env_ch)
    cfg = load_config()
    ch = cfg.get("channel")
    return int(ch) if isinstance(ch, int) else 1
