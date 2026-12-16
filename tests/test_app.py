"""Tests for application bootstrap and the module entry point."""

import logging
import runpy
import sys

import pytest

from public_wifi_portal import app, settings_store, ui, webview


class TestDefaultLogFile:
    def test_sits_next_to_settings(self, monkeypatch):
        monkeypatch.setattr(
            settings_store, "get_settings_path", lambda: "/tmp/cfg/settings.json"
        )
        assert app.default_log_file() == "/tmp/cfg/app.log"


class TestMain:
    def test_webview_mode_delegates_to_helper(self, monkeypatch):
        called = {}

        def fake_webview_main(args):
            called["args"] = args
            return 7

        monkeypatch.setattr(sys, "argv", ["app", "--webview", "http://portal", "Title"])
        monkeypatch.setattr(webview, "main", fake_webview_main)
        with pytest.raises(SystemExit) as exc_info:
            app.main()
        assert exc_info.value.code == 7
        assert called["args"] == ["http://portal", "Title"]

    def test_normal_run_configures_logging_and_starts_ui(self, monkeypatch, tmp_path):
        log_file = tmp_path / "logs" / "app.log"
        monkeypatch.setattr(sys, "argv", ["app"])
        monkeypatch.setattr(app, "default_log_file", lambda: str(log_file))
        setup_calls = []
        monkeypatch.setattr(
            app, "setup_logging", lambda level, path: setup_calls.append((level, path))
        )

        created = {}

        class FakeRoot:
            def __init__(self):
                self.mainloop_called = False

            def mainloop(self):
                self.mainloop_called = True

        class FakePortalApp:
            def __init__(self, root):
                created["root"] = root

        monkeypatch.setattr(app.tk, "Tk", FakeRoot)
        monkeypatch.setattr(ui, "PortalApp", FakePortalApp)

        app.main()

        assert setup_calls == [(logging.INFO, str(log_file))]
        assert log_file.parent.exists()
        assert isinstance(created["root"], FakeRoot)
        assert created["root"].mainloop_called

    def test_log_directory_failure_is_tolerated(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["app"])
        monkeypatch.setattr(app, "default_log_file", lambda: "/nope/app.log")
        monkeypatch.setattr(
            app.os, "makedirs", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("no"))
        )
        setup_calls = []
        monkeypatch.setattr(
            app, "setup_logging", lambda level, path: setup_calls.append((level, path))
        )

        class FakeRoot:
            def mainloop(self):
                pass

        class FakePortalApp:
            def __init__(self, root):
                pass

        monkeypatch.setattr(app.tk, "Tk", FakeRoot)
        monkeypatch.setattr(ui, "PortalApp", FakePortalApp)

        app.main()
        assert setup_calls == [(logging.INFO, None)]


class TestModuleEntryPoint:
    def test_python_m_package_calls_main(self, monkeypatch):
        called = []
        monkeypatch.setattr(app, "main", lambda: called.append(True))
        runpy.run_module("public_wifi_portal", run_name="__main__")
        assert called == [True]

    def test_importing_entry_module_does_not_run_main(self, monkeypatch):
        import importlib

        called = []
        monkeypatch.setattr(app, "main", lambda: called.append(True))
        module = importlib.import_module("public_wifi_portal.__main__")
        assert module is not None
        assert called == []
