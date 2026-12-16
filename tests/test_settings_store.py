"""Tests for settings persistence."""

import json
import os

import pytest

from public_wifi_portal import settings_store
from public_wifi_portal.settings_store import (
    clear_settings,
    default_settings,
    get_settings_path,
    load_settings,
    save_settings,
    validate_settings,
)


class TestSettingsPath:
    """Config path honours XDG_CONFIG_HOME and defaults to ~/.config."""

    def test_uses_xdg_config_home(self, monkeypatch, tmp_path):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        assert get_settings_path() == str(
            tmp_path / "public-wifi-portal" / "settings.json"
        )

    def test_defaults_to_home_config(self, monkeypatch):
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        monkeypatch.setenv("HOME", "/home/tester")
        assert get_settings_path() == (
            "/home/tester/.config/public-wifi-portal/settings.json"
        )


class TestDefaultsAndValidation:
    """Defaults and per-field fallbacks."""

    def test_default_settings(self):
        assert default_settings() == {
            "language": "en",
            "auto_open": True,
            "check_updates": True,
        }

    def test_validate_non_dict_returns_defaults(self, monkeypatch):
        monkeypatch.setattr(settings_store, "detect_system_language", lambda: "en")
        assert validate_settings(["bad"]) == default_settings()

    def test_validate_missing_language_detects_os_locale(self, monkeypatch):
        monkeypatch.setattr(settings_store, "detect_system_language", lambda: "ru")
        assert validate_settings({})["language"] == "ru"

    def test_validate_keeps_valid_values(self):
        raw = {"language": "ru", "auto_open": False, "check_updates": False}
        assert validate_settings(raw) == raw

    def test_validate_invalid_values_fall_back(self):
        raw = {"language": "de", "auto_open": "yes", "check_updates": 1}
        assert validate_settings(raw) == {
            "language": "en",
            "auto_open": True,
            "check_updates": True,
        }


class TestLoadSettings:
    """load_settings is forgiving."""

    def test_missing_file_returns_detected_defaults(self, monkeypatch, tmp_path):
        monkeypatch.setattr(settings_store, "detect_system_language", lambda: "ru")
        assert load_settings(str(tmp_path / "missing.json")) == {
            "language": "ru",
            "auto_open": True,
            "check_updates": True,
        }

    def test_corrupt_json_returns_defaults(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text("{broken", encoding="utf-8")
        assert load_settings(str(path)) == default_settings()

    def test_non_object_payload_returns_defaults(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text("[]", encoding="utf-8")
        assert load_settings(str(path)) == default_settings()

    def test_missing_settings_object_returns_defaults(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text('{"version": 1}', encoding="utf-8")
        assert load_settings(str(path)) == default_settings()

    def test_valid_file_loads(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "settings": {
                        "language": "ru",
                        "auto_open": False,
                        "check_updates": False,
                    },
                }
            ),
            encoding="utf-8",
        )
        assert load_settings(str(path)) == {
            "language": "ru",
            "auto_open": False,
            "check_updates": False,
        }

    def test_default_path_is_used(self, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        target = tmp_path / "public-wifi-portal" / "settings.json"
        target.parent.mkdir(parents=True)
        target.write_text(
            json.dumps({"version": 1, "settings": {"language": "ru"}}),
            encoding="utf-8",
        )
        assert load_settings()["language"] == "ru"


class TestSaveSettings:
    """Atomic save with cleanup on failure."""

    def test_roundtrip(self, tmp_path):
        path = tmp_path / "sub" / "settings.json"
        settings = {"language": "ru", "auto_open": False, "check_updates": True}
        assert save_settings(settings, str(path)) is True
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload == {"version": 1, "settings": settings}
        assert load_settings(str(path)) == settings

    def test_default_path_is_used(self, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        assert save_settings(default_settings()) is True
        assert (tmp_path / "public-wifi-portal" / "settings.json").exists()

    def test_mkdir_failure_returns_false(self, tmp_path, monkeypatch):
        def fail_makedirs(*args, **kwargs):
            raise OSError("read-only")

        monkeypatch.setattr(os, "makedirs", fail_makedirs)
        assert save_settings(default_settings(), str(tmp_path / "x" / "settings.json")) is False

    def test_render_error_cleans_up_temp_file(self, tmp_path, monkeypatch):
        path = tmp_path / "settings.json"

        def fail_dump(*args, **kwargs):
            raise RuntimeError("serialization failed")

        monkeypatch.setattr(json, "dump", fail_dump)
        with pytest.raises(RuntimeError):
            save_settings(default_settings(), str(path))
        assert list(tmp_path.iterdir()) == []

    def test_replace_error_and_cleanup_error_returns_false(self, tmp_path, monkeypatch):
        path = tmp_path / "settings.json"

        def fail_replace(src, dst):
            raise OSError("rename failed")

        def fail_remove(target):
            raise OSError("remove failed")

        monkeypatch.setattr(os, "replace", fail_replace)
        monkeypatch.setattr(os, "remove", fail_remove)
        assert save_settings(default_settings(), str(path)) is False


class TestClearSettings:
    """Removing the settings file."""

    def test_removes_existing_file(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text("{}", encoding="utf-8")
        assert clear_settings(str(path)) is True
        assert not path.exists()

    def test_missing_file_is_success(self, tmp_path):
        assert clear_settings(str(tmp_path / "missing.json")) is True

    def test_remove_error_returns_false(self, tmp_path, monkeypatch):
        path = tmp_path / "settings.json"
        path.write_text("{}", encoding="utf-8")

        def fail_remove(target):
            raise OSError("permission denied")

        monkeypatch.setattr(os, "remove", fail_remove)
        assert clear_settings(str(path)) is False

    def test_default_path_is_used(self, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        target = tmp_path / "public-wifi-portal" / "settings.json"
        target.parent.mkdir(parents=True)
        target.write_text("{}", encoding="utf-8")
        assert clear_settings() is True
