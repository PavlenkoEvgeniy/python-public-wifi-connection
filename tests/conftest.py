"""Pytest configuration for public_wifi_portal tests."""

import os
import sys

import pytest

# Add src to path so tests run without installing the package.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


@pytest.fixture(autouse=True)
def _reset_global_state(tmp_path, monkeypatch):
    """Isolate settings, language catalogs and WebKit cache between tests."""
    from public_wifi_portal import i18n, login_opener

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    i18n._catalogs.clear()
    i18n.set_language("en")
    login_opener.reset_webview_cache()
    yield
    i18n._catalogs.clear()
    i18n.set_language("en")
    login_opener.reset_webview_cache()
