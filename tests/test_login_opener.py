"""Tests for opening the portal sign-in page."""

import subprocess
import sys

from public_wifi_portal import login_opener
from public_wifi_portal.login_opener import (
    LoginHandle,
    check_embedded_webview,
    embedded_webview_available,
    get_webview_script_path,
    is_web_url,
    launch_webview,
    open_in_browser,
    open_login_page,
    reset_webview_cache,
    system_python,
)


class FakeProcess:
    """Minimal subprocess.Popen stand-in."""

    def __init__(self, poll_values=None, terminate_error=None):
        self.poll_values = list(poll_values or [None])
        self.terminated = False
        self.terminate_error = terminate_error

    def poll(self):
        if len(self.poll_values) > 1:
            return self.poll_values.pop(0)
        return self.poll_values[0]

    def terminate(self):
        if self.terminate_error is not None:
            raise self.terminate_error
        self.terminated = True


class TestUrlAndPaths:
    """URL validation and locating the helper script and interpreter."""

    def test_web_urls(self):
        assert is_web_url("http://example.com")
        assert is_web_url("https://example.com/login")
        assert not is_web_url("file:///etc/passwd")
        assert not is_web_url(None)

    def test_source_script_path(self):
        path = get_webview_script_path()
        assert path.endswith("public_wifi_portal/webview.py")

    def test_frozen_script_path(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
        assert get_webview_script_path() == str(
            tmp_path / "public_wifi_portal" / "webview.py"
        )

    def test_system_python_prefers_usr_bin(self, monkeypatch):
        monkeypatch.setattr(login_opener.os.path, "exists", lambda path: True)
        assert system_python() == "/usr/bin/python3"

    def test_system_python_falls_back_to_which(self, monkeypatch):
        monkeypatch.setattr(login_opener.os.path, "exists", lambda path: False)
        monkeypatch.setattr(login_opener.shutil, "which", lambda name: "/opt/python3")
        assert system_python() == "/opt/python3"

    def test_system_python_last_resort(self, monkeypatch):
        monkeypatch.setattr(login_opener.os.path, "exists", lambda path: False)
        monkeypatch.setattr(login_opener.shutil, "which", lambda name: None)
        assert system_python() == "python3"


class TestWebviewDetection:
    """Availability check and its cache."""

    def test_successful_check(self):
        def runner(command, **kwargs):
            assert command[0] == "/custom/python"
            assert command[1] == "-c"
            assert kwargs["check"] is False
            return subprocess.CompletedProcess(command, 0)

        assert check_embedded_webview(python="/custom/python", runner=runner)

    def test_failed_check(self):
        runner = lambda command, **kwargs: subprocess.CompletedProcess(command, 1)
        assert not check_embedded_webview(runner=runner)

    def test_check_oserror(self):
        def runner(command, **kwargs):
            raise OSError("no python")

        assert not check_embedded_webview(runner=runner)

    def test_check_timeout(self):
        def runner(command, **kwargs):
            raise subprocess.TimeoutExpired(command, 1)

        assert not check_embedded_webview(runner=runner)

    def test_available_is_cached(self, monkeypatch):
        calls = []

        def fake_check():
            calls.append(1)
            return True

        monkeypatch.setattr(login_opener, "check_embedded_webview", fake_check)
        reset_webview_cache()
        assert embedded_webview_available() is True
        assert embedded_webview_available() is True
        assert len(calls) == 1
        reset_webview_cache()
        assert embedded_webview_available() is True
        assert len(calls) == 2

    def test_available_can_be_false(self, monkeypatch):
        monkeypatch.setattr(login_opener, "check_embedded_webview", lambda: False)
        reset_webview_cache()
        assert embedded_webview_available() is False


class TestLoginHandle:
    """The handle tracks and closes the embedded login process."""

    def test_running_and_close(self):
        process = FakeProcess([None, None, 0])
        handle = LoginHandle("webview", "http://x", process)
        assert handle.is_running()
        handle.close()
        assert process.terminated
        assert not handle.is_running()

    def test_close_finished_process_does_nothing(self):
        process = FakeProcess([0])
        handle = LoginHandle("webview", "http://x", process)
        handle.close()
        assert not process.terminated

    def test_close_ignores_oserror(self):
        process = FakeProcess([None], terminate_error=OSError("gone"))
        handle = LoginHandle("webview", "http://x", process)
        handle.close()

    def test_no_process_is_not_running(self):
        handle = LoginHandle("browser", "http://x")
        assert not handle.is_running()
        handle.close()


class TestOpening:
    """Embedded window launch and browser fallback."""

    def test_launch_webview_starts_process(self):
        captured = {}

        def popen(command, **kwargs):
            captured["command"] = command
            captured["kwargs"] = kwargs
            return FakeProcess([None])

        handle = launch_webview(
            "http://portal/login", "Sign in", popen=popen, python="/usr/bin/python3"
        )
        assert handle.kind == "webview"
        assert handle.url == "http://portal/login"
        assert handle.is_running()
        command = captured["command"]
        assert command[0] == "/usr/bin/python3"
        assert command[1].endswith("webview.py")
        assert command[2:] == ["http://portal/login", "Sign in"]
        assert captured["kwargs"]["stdout"] == subprocess.DEVNULL

    def test_launch_webview_popen_failure(self):
        def popen(command, **kwargs):
            raise OSError("exec failed")

        handle = launch_webview("http://portal/login", "Sign in", popen=popen)
        assert handle.kind == "failed"
        assert handle.process is None

    def test_open_login_page_uses_webview_when_available(self, monkeypatch):
        called = {}

        def fake_launch(url, title, popen):
            called["url"] = url
            return LoginHandle("webview", url)

        monkeypatch.setattr(login_opener, "launch_webview", fake_launch)
        handle = open_login_page("http://portal", "Title", available=True)
        assert handle.kind == "webview"
        assert called["url"] == "http://portal"

    def test_open_login_page_falls_back_to_browser(self):
        opened = []
        handle = open_login_page(
            "http://portal",
            "Title",
            available=False,
            browser_open=lambda url: opened.append(url) or True,
        )
        assert handle.kind == "browser"
        assert opened == ["http://portal"]

    def test_open_login_page_browser_failure(self):
        handle = open_login_page(
            "http://portal", "Title", available=False, browser_open=lambda url: False
        )
        assert handle.kind == "failed"

    def test_open_login_page_autodetects_availability(self, monkeypatch):
        monkeypatch.setattr(login_opener, "embedded_webview_available", lambda: False)
        handle = open_login_page(
            "http://portal", "Title", browser_open=lambda url: True
        )
        assert handle.kind == "browser"

    def test_open_login_page_rejects_non_web_url(self):
        handle = open_login_page("javascript:alert(1)", "Title", available=True)
        assert handle.kind == "failed"

    def test_open_in_browser_success_and_failures(self):
        assert open_in_browser("https://portal", lambda url: True) is True
        assert open_in_browser("https://portal", lambda url: False) is False
        assert open_in_browser("ftp://portal", lambda url: True) is False
