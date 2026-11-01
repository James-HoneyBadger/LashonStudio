"""Persisted preferences for Lashon Studio.

Preferences live in ``$XDG_CONFIG_HOME/lashon/studio.json`` (or
``~/.config/lashon/studio.json``). ``LASHON_CONFIG_DIR`` overrides the
directory, which keeps tests off the user's real configuration.

Unknown keys are preserved, so a newer Studio can read an older file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

FILENAME = "studio.json"
MAX_RECENTS = 8


def config_dir() -> Path:
    """Directory that holds Studio preferences."""
    override = os.environ.get("LASHON_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / "lashon"


def settings_path() -> Path:
    """Full path of the preferences file."""
    return config_dir() / FILENAME


def load() -> Dict[str, Any]:
    """Read the preferences file; an unreadable file reads as empty."""
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(**values: Any) -> Dict[str, Any]:
    """Merge ``values`` into the preferences file and return the result."""
    data = {**load(), **values}
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    except OSError:  # pragma: no cover - read-only or missing home
        return data
    return data


def get(key: str, default: Any = None) -> Any:
    """A single preference."""
    return load().get(key, default)


# ---------------------------------------------------------------------------
# Recent projects
# ---------------------------------------------------------------------------


def recent_projects() -> List[str]:
    """Saved project paths, most recent first.

    Entries that no longer exist are dropped so the welcome screen never
    offers a dead link.
    """
    stored = load().get("recent_projects", [])
    if not isinstance(stored, list):
        return []
    paths = [str(item) for item in stored if isinstance(item, str)]
    return [path for path in paths if Path(path).exists()]


def add_recent(path: str | Path) -> List[str]:
    """Record ``path`` as the most recently opened project."""
    resolved = str(Path(path).expanduser().resolve())
    paths = [item for item in recent_projects() if item != resolved]
    paths.insert(0, resolved)
    paths = paths[:MAX_RECENTS]
    save(recent_projects=paths)
    return paths


def clear_recents() -> None:
    """Forget every recent project."""
    save(recent_projects=[])
