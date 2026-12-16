"""Persistence of saved settings between sessions.

Settings are stored as versioned JSON in the user's config directory and loaded
back on the next launch. Loading is forgiving: a corrupt file falls back to
defaults, and each invalid field falls back to its own default while the
remaining fields load as-is.
"""

import json
import os
import tempfile
from typing import Any, Optional

from .config import config
from .i18n import detect_system_language, validate_language
from .logging_config import get_logger

logger = get_logger(__name__)

SETTINGS_VERSION = 1
SETTINGS_DIR_NAME = "public-wifi-portal"
SETTINGS_FILENAME = "settings.json"


def get_settings_path() -> str:
    """Get the path of the settings file (XDG config directory on Linux)."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, SETTINGS_DIR_NAME, SETTINGS_FILENAME)


def default_settings() -> dict:
    """Return a complete settings mapping with every default value."""
    return {
        "language": config.default_language,
        "auto_open": config.default_auto_open,
        "check_updates": config.default_check_updates,
    }


def validate_settings(raw: Any) -> dict:
    """Validate saved values one by one; invalid ones fall back to defaults."""
    if not isinstance(raw, dict):
        raw = {}

    # An absent language means the file predates the setting, so the OS locale
    # is the best default for both fresh and upgraded installs.
    settings: dict[str, Any] = {
        "language": (
            validate_language(raw["language"])
            if "language" in raw
            else detect_system_language()
        ),
        "auto_open": (
            raw["auto_open"]
            if isinstance(raw.get("auto_open"), bool)
            else config.default_auto_open
        ),
        "check_updates": (
            raw["check_updates"]
            if isinstance(raw.get("check_updates"), bool)
            else config.default_check_updates
        ),
    }
    return settings


def load_settings(path: Optional[str] = None) -> dict:
    """Load settings from disk, falling back to defaults on any problem."""
    target = path or get_settings_path()
    try:
        with open(target, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return validate_settings({})

    if not isinstance(payload, dict):
        return validate_settings({})
    raw = payload.get("settings")
    if not isinstance(raw, dict):
        return validate_settings({})
    return validate_settings(raw)


def save_settings(settings: dict, path: Optional[str] = None) -> bool:
    """Save settings atomically to the settings file."""
    target = path or get_settings_path()
    payload = {"version": SETTINGS_VERSION, "settings": settings}
    try:
        directory = os.path.dirname(target)
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            prefix=".settings-", suffix=".tmp", dir=directory
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, target)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except OSError as exc:
        logger.warning("Could not save settings to %s: %s", target, exc)
        return False
    return True


def clear_settings(path: Optional[str] = None) -> bool:
    """Delete the saved settings file (a missing file counts as success)."""
    target = path or get_settings_path()
    try:
        os.remove(target)
    except FileNotFoundError:
        return True
    except OSError as exc:
        logger.warning("Could not remove settings %s: %s", target, exc)
        return False
    return True
