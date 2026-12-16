"""Tests for the Tkinter main window.

The tests need a display (CI runs them under xvfb-run) and inject fakes for
network probing, login opening and update checks, so no real network or
browser is touched.
"""

import logging
import time
import tkinter as tk

import pytest

tk = pytest.importorskip("tkinter")

from public_wifi_portal import __version__, config, ui  # noqa: E402
from public_wifi_portal.login_opener import LoginHandle  # noqa: E402
from public_wifi_portal.portal import NetworkState, PortalStatus  # noqa: E402
from public_wifi_portal.update_checker import UpdateInfo  # noqa: E402
from public_wifi_portal.wifi_info import WifiConnection  # noqa: E402


class FakeThread:
    """Thread stand-in that runs synchronously and records itself."""

    created = []

    def __init__(self, target=None, args=(), daemon=None):
        self.target = target
        self.args = args
        self.daemon = daemon
        self.started = False
        FakeThread.created.append(self)

    def start(self):
        self.started = True
        if self.target is not None:
            self.target(*self.args)


class FakeHandle:
    def __init__(self, kind="webview", running=False):
        self.kind = kind
        self.running = running
        self.closed = 0

    def is_running(self):
        return self.running

    def close(self):
        self.closed += 1


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk is unavailable: {exc}")
    window.withdraw()
    try:
        yield window
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass


@pytest.fixture(autouse=True)
def _reset_threads():
    FakeThread.created = []
    yield
    FakeThread.created = []


@pytest.fixture
def fakes(monkeypatch):
    """Collect callbacks and UI side effects."""
    state = {
        "status": PortalStatus(NetworkState.OFFLINE),
        "status_error": None,
        "wifi": None,
        "wifi_error": None,
        "login_result": FakeHandle("browser"),
        "login_error": None,
        "login_calls": [],
        "browser_result": True,
        "browser_calls": [],
        "webview_available": True,
        "webview_error": None,
        "update_result": None,
        "update_error": None,
        "dialogs": [],
        "about_calls": [],
        "update_dialogs": [],
        "saved_settings": [],
    }

    def detect_fn():
        if state["status_error"]:
            raise state["status_error"]
        return state["status"]

    def wifi_fn():
        if state["wifi_error"]:
            raise state["wifi_error"]
        return state["wifi"]

    def open_login_fn(url, title):
        state["login_calls"].append((url, title))
        if state["login_error"]:
            raise state["login_error"]
        return state["login_result"]

    def open_browser_fn(url):
        state["browser_calls"].append(url)
        return state["browser_result"]

    def webview_available_fn():
        if state["webview_error"]:
            raise state["webview_error"]
        return state["webview_available"]

    def update_check_fn():
        if state["update_error"]:
            raise state["update_error"]
        return state["update_result"]

    def show_info(title, message, parent=None):
        state["dialogs"].append(("info", title, message))

    def show_warning(title, message, parent=None):
        state["dialogs"].append(("warning", title, message))

    def save_settings(settings):
        state["saved_settings"].append(dict(settings))
        return True

    class FakeAbout:
        def __init__(self, parent):
            state["about_calls"].append(parent)

    class FakeUpdateDialog:
        def __init__(self, parent, info):
            state["update_dialogs"].append((parent, info))

    monkeypatch.setattr(ui.ErrorDialog, "show_info", staticmethod(show_info))
    monkeypatch.setattr(ui.ErrorDialog, "show_warning", staticmethod(show_warning))
    monkeypatch.setattr(ui, "save_settings", save_settings)
    monkeypatch.setattr(ui, "AboutDialog", FakeAbout)
    monkeypatch.setattr(ui, "UpdateDialog", FakeUpdateDialog)
    monkeypatch.setattr(ui.threading, "Thread", FakeThread)
    state["detect_fn"] = detect_fn
    state["wifi_fn"] = wifi_fn
    state["open_login_fn"] = open_login_fn
    state["open_browser_fn"] = open_browser_fn
    state["webview_available_fn"] = webview_available_fn
    state["update_check_fn"] = update_check_fn
    return state


def make_app(root, fakes, **overrides):
    kwargs = dict(
        detect_fn=fakes["detect_fn"],
        wifi_fn=fakes["wifi_fn"],
        open_login_fn=fakes["open_login_fn"],
        open_browser_fn=fakes["open_browser_fn"],
        webview_available_fn=fakes["webview_available_fn"],
        update_check_fn=fakes["update_check_fn"],
        start_checks=False,
    )
    kwargs.update(overrides)
    return ui.PortalApp(root, **kwargs)


PORTAL = PortalStatus(NetworkState.PORTAL, "http://portal.example/login")


class TestInitialWindow:
    """Construction, widgets and settings."""

    def test_builds_window_in_checking_state(self, root, fakes):
        app = make_app(root, fakes)
        assert app.state_badge.cget("text") == "Checking network…"
        assert app.url_var.get() == "—"
        assert str(app.login_button.cget("state")) == "disabled"
        assert str(app.browser_button.cget("state")) == "disabled"
        assert str(app.check_button.cget("state")) == "disabled"
        assert app.wifi_label.cget("text") == "Wi-Fi: not connected"
        assert app.portal_hint.cget("text") == (
            "The sign-in page opens in a built-in WebKit window."
        )
        assert app.last_check_var.get() == "Last check: —"
        app._on_close()

    def test_browser_hint_when_webkit_is_unavailable(self, root, fakes):
        fakes["webview_available"] = False
        app = make_app(root, fakes)
        assert app.portal_hint.cget("text") == (
            "WebKit is not available — the sign-in page opens in the system browser."
        )
        app._on_close()

    def test_webkit_check_failure_falls_back_to_browser_hint(
        self, root, fakes, caplog
    ):
        fakes["webview_error"] = RuntimeError("check failed")
        with caplog.at_level(logging.WARNING, logger=ui.logger.name):
            app = make_app(root, fakes)
        assert "Could not check WebKit availability" in caplog.text
        assert "system browser" in app.portal_hint.cget("text")
        app._on_close()

    def test_icon_failures_are_logged(self, root, fakes, monkeypatch, caplog):
        def broken_icon(size=None):
            raise FileNotFoundError("missing")

        monkeypatch.setattr(ui, "load_icon_image", broken_icon)
        with caplog.at_level(logging.WARNING, logger=ui.logger.name):
            app = make_app(root, fakes)
        assert "Could not set the window icon" in caplog.text
        assert "Could not load the header icon" in caplog.text
        assert app._header_icon is None
        app._on_close()

    def test_loads_saved_settings(self, root, fakes, monkeypatch):
        monkeypatch.setattr(
            ui,
            "load_settings",
            lambda: {"language": "ru", "auto_open": False, "check_updates": False},
        )
        app = make_app(root, fakes)
        assert app.language_var.get() == "ru"
        assert app.auto_open_var.get() is False
        assert app.check_updates_var.get() is False
        app._on_close()

    def test_start_checks_runs_first_check(self, root, fakes):
        fakes["status"] = PortalStatus(NetworkState.ONLINE)
        app = make_app(root, fakes, start_checks=True)
        assert FakeThread.created and FakeThread.created[0].started
        app._poll_events()
        assert app._status.state is NetworkState.ONLINE
        app._on_close()


class TestRendering:
    """Status and Wi-Fi rendering for every state."""

    @pytest.mark.parametrize(
        "status, wifi, badge, detail, url, disabled, wifi_text",
        [
            (
                PortalStatus(NetworkState.ONLINE),
                WifiConnection("wlp2s0", "Home"),
                "Internet available",
                "The network is online. No sign-in is needed.",
                "—",
                True,
                "Wi-Fi: Home (wlp2s0)",
            ),
            (
                PORTAL,
                WifiConnection("wlp2s0", ""),
                "Wi-Fi sign-in required",
                "The network redirects requests to a sign-in page. Open it and sign in.",
                "http://portal.example/login",
                False,
                "Wi-Fi: connected (wlp2s0)",
            ),
            (
                PortalStatus(NetworkState.PORTAL),
                None,
                "Wi-Fi sign-in required",
                "The network redirects requests to a sign-in page. Open it and sign in.",
                "—",
                True,
                "Wi-Fi: not connected",
            ),
            (
                PortalStatus(NetworkState.OFFLINE),
                None,
                "No connection",
                "Could not reach the connectivity check servers. Check your Wi-Fi connection.",
                "—",
                True,
                "Wi-Fi: not connected",
            ),
        ],
    )
    def test_handle_status_updates_widgets(
        self,
        root,
        fakes,
        status,
        wifi,
        badge,
        detail,
        url,
        disabled,
        wifi_text,
    ):
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        app._handle_status(status, wifi)
        assert app.state_badge.cget("text") == badge
        assert app.state_detail.cget("text") == detail
        assert app.url_var.get() == url
        expected_button_state = "disabled" if disabled else "normal"
        assert str(app.login_button.cget("state")) == expected_button_state
        assert str(app.browser_button.cget("state")) == expected_button_state
        assert str(app.check_button.cget("state")) == "normal"
        assert app.wifi_label.cget("text") == wifi_text
        assert not app.last_check_var.get().endswith("—")
        assert app.status_var.get() == "Ready"
        app._on_close()

    def test_checking_render_disables_actions(self, root, fakes):
        app = make_app(root, fakes)
        app._render_status(PORTAL, None)
        assert str(app.login_button.cget("state")) == "normal"
        app._render_status(None, None)
        assert app.state_badge.cget("text") == "Checking network…"
        assert app.url_var.get() == "—"
        assert str(app.login_button.cget("state")) == "disabled"
        assert str(app.check_button.cget("state")) == "disabled"
        app._on_close()


class TestConnectivityChecks:
    """Background checks and their queue handling."""

    def test_manual_check_runs_worker_and_polls_event(self, root, fakes):
        fakes["status"] = PORTAL
        fakes["wifi"] = WifiConnection("wlp2s0", "Airport")
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        app.check_now_manual()
        assert str(app.check_button.cget("state")) == "disabled"  # still checking
        assert app.status_var.get() == "Checking network…"
        app._poll_events()
        assert app._status == PORTAL
        assert app._wifi == WifiConnection("wlp2s0", "Airport")
        assert app._checking is False
        app._on_close()

    def test_detect_error_becomes_offline_and_wifi_error_is_ignored(
        self, root, fakes, caplog
    ):
        fakes["status_error"] = RuntimeError("probe crashed")
        fakes["wifi_error"] = RuntimeError("no nmcli")
        app = make_app(root, fakes)
        with caplog.at_level(logging.DEBUG, logger=ui.logger.name):
            app.check_now()
            app._poll_events()
        assert app._status.state is NetworkState.OFFLINE
        assert app._status.detail == "probe crashed"
        assert app._wifi is None
        assert "Wi-Fi info failed" in caplog.text
        app._on_close()

    def test_second_check_while_checking_is_ignored(self, root, fakes):
        app = make_app(root, fakes)
        app._checking = True
        assert app.check_now() is None
        app._checking = False
        app._on_close()

    def test_check_while_closing_is_ignored(self, root, fakes):
        app = make_app(root, fakes)
        app._closing = True
        assert app.check_now() is None
        app._closing = False
        app._on_close()

    def test_auto_check_timer_calls_check_now(self, root, fakes):
        app = make_app(root, fakes)
        called = []
        app.check_now = lambda manual=False: called.append(manual)
        app._check_after_id = "timer"
        app._auto_check()
        assert called == [False]
        assert app._check_after_id is None
        app._on_close()

    def test_poll_events_stops_after_close(self, root, fakes):
        app = make_app(root, fakes)
        app._closing = True
        app._poll_events()
        assert app._poll_after_id is not None
        app._closing = False
        app._on_close()

    def test_poll_events_handles_empty_queue_and_reschedules(self, root, fakes):
        app = make_app(root, fakes)
        app._poll_events()
        assert app._poll_after_id is not None
        app._on_close()

    def test_handle_event_dispatches_status_and_update(self, root, fakes):
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        app._handle_event(("status", PortalStatus(NetworkState.ONLINE), None))
        assert app._status.state is NetworkState.ONLINE
        app._handle_event(("update", False, None, None))
        assert app._update_check_running is False
        app._handle_event(("unknown",))  # ignored
        app._on_close()


class TestAutoOpenAndLogin:
    """Auto-opening, deduplication and login page actions."""

    def test_portal_auto_opens_once_per_url(self, root, fakes):
        app = make_app(root, fakes)
        app._handle_status(PORTAL, None)
        assert fakes["login_calls"] == [
            (
                "http://portal.example/login",
                "Public Wi-Fi Portal — Sign-in page",
            )
        ]
        app._handle_status(PORTAL, None)
        assert len(fakes["login_calls"]) == 1

        other = PortalStatus(NetworkState.PORTAL, "http://other.example/login")
        app._handle_status(other, None)
        assert len(fakes["login_calls"]) == 2
        app._on_close()

    def test_online_resets_auto_open_and_closes_handle(self, root, fakes):
        handle = FakeHandle("webview", running=True)
        fakes["login_result"] = handle
        app = make_app(root, fakes)
        app._handle_status(PORTAL, None)
        assert app._login_handle is handle
        assert app._auto_opened_url == PORTAL.portal_url
        app._handle_status(PortalStatus(NetworkState.ONLINE), None)
        assert handle.closed == 1
        assert app._login_handle is None
        assert app._auto_opened_url is None
        app._on_close()

    def test_auto_open_disabled_does_not_open(self, root, fakes):
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        app._handle_status(PORTAL, None)
        assert fakes["login_calls"] == []
        app._on_close()

    def test_portal_without_url_and_offline_do_not_open(self, root, fakes):
        app = make_app(root, fakes)
        app._handle_status(PortalStatus(NetworkState.PORTAL), None)
        app._handle_status(PortalStatus(NetworkState.OFFLINE), None)
        assert fakes["login_calls"] == []
        app._on_close()

    def test_open_login_page_requires_portal_url(self, root, fakes):
        app = make_app(root, fakes)
        app.open_login_page()
        app._status = PortalStatus(NetworkState.ONLINE)
        app.open_login_page()
        assert fakes["login_calls"] == []
        app._on_close()

    @pytest.mark.parametrize(
        "kind, status_text",
        [
            ("webview", "Opened the sign-in page in the built-in window"),
            ("browser", "Opened the sign-in page in the browser"),
        ],
    )
    def test_open_login_page_kinds(self, root, fakes, kind, status_text):
        fakes["login_result"] = FakeHandle(kind)
        app = make_app(root, fakes)
        app._status = PORTAL
        app.open_login_page()
        assert app.status_var.get() == status_text
        assert fakes["dialogs"] == []
        app._on_close()

    def test_open_login_page_failure_shows_warning(self, root, fakes):
        fakes["login_result"] = FakeHandle("failed")
        app = make_app(root, fakes)
        app._status = PORTAL
        app.open_login_page()
        assert app.status_var.get() == "Could not open the sign-in page"
        assert fakes["dialogs"][0][0] == "warning"
        assert "http://portal.example/login" in fakes["dialogs"][0][2]
        app._on_close()

    def test_open_login_page_reuses_running_handle(self, root, fakes):
        running = FakeHandle("webview", running=True)
        fakes["login_result"] = running
        app = make_app(root, fakes)
        app._status = PORTAL
        app.open_login_page()
        assert len(fakes["login_calls"]) == 1
        app.open_login_page()
        assert len(fakes["login_calls"]) == 1
        app._on_close()

    def test_open_login_page_reopens_after_handle_exits(self, root, fakes):
        first = FakeHandle("webview", running=False)
        fakes["login_result"] = first
        app = make_app(root, fakes)
        app._status = PORTAL
        app.open_login_page()
        app.open_login_page()
        assert len(fakes["login_calls"]) == 2
        app._on_close()

    def test_open_in_browser_requires_url(self, root, fakes):
        app = make_app(root, fakes)
        app.open_in_browser()
        app._status = PortalStatus(NetworkState.ONLINE)
        app.open_in_browser()
        assert fakes["browser_calls"] == []
        app._on_close()

    def test_open_in_browser_success_and_failure(self, root, fakes):
        app = make_app(root, fakes)
        app._status = PORTAL
        app.open_in_browser()
        assert fakes["browser_calls"] == ["http://portal.example/login"]
        assert app.status_var.get() == "Opened the sign-in page in the browser"

        fakes["browser_result"] = False
        app.open_in_browser()
        assert app.status_var.get() == "Could not open the sign-in page"
        assert fakes["dialogs"][-1][0] == "warning"
        app._on_close()


class TestScheduling:
    """Periodic check scheduling."""

    def test_online_uses_long_interval_and_replaces_pending_timer(
        self, root, fakes, monkeypatch
    ):
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        scheduled = []
        canceled = []
        monkeypatch.setattr(
            app.root,
            "after",
            lambda delay, func: scheduled.append((delay, func)) or f"id{len(scheduled)}",
        )
        monkeypatch.setattr(
            app.root, "after_cancel", lambda ident: canceled.append(ident)
        )
        app._auto_checks = True
        app._handle_status(PortalStatus(NetworkState.ONLINE), None)
        assert scheduled[-1] == (config.config.online_check_interval_ms, app._auto_check)
        app._handle_status(PORTAL, None)
        assert canceled
        assert scheduled[-1] == (config.config.check_interval_ms, app._auto_check)
        # Restore the real after before close so after_cancel is safe.
        monkeypatch.undo()
        app._on_close()

    def test_scheduling_disabled_does_nothing(self, root, fakes):
        app = make_app(root, fakes)
        app.auto_open_var.set(False)
        app._auto_checks = False
        app._handle_status(PortalStatus(NetworkState.ONLINE), None)
        assert app._check_after_id is None
        app._auto_checks = True
        app._closing = True
        app._schedule_next_check(PortalStatus(NetworkState.ONLINE))
        assert app._check_after_id is None
        app._closing = False
        app._on_close()


class TestSettingsAndMenus:
    """Settings toggles, language and close behavior."""

    def test_toggles_persist_settings(self, root, fakes):
        app = make_app(root, fakes)
        app.language_var.set("ru")
        app.auto_open_var.set(False)
        app.check_updates_var.set(False)
        app._on_auto_open_toggle()
        app._on_check_updates_toggle()
        assert fakes["saved_settings"][-1] == {
            "language": "ru",
            "auto_open": False,
            "check_updates": False,
        }
        app._on_close()

    def test_language_selection_persists_and_shows_restart_info(self, root, fakes):
        app = make_app(root, fakes)
        app.language_var.set("ru")
        app._on_language_selected()
        assert fakes["saved_settings"][-1]["language"] == "ru"
        assert fakes["dialogs"][-1] == (
            "info",
            "Language Changed",
            "The interface language will change after the application is restarted.",
        )
        app._on_close()

    def test_close_cancels_pending_timers_and_closes_window(self, root, fakes):
        handle = FakeHandle("webview", running=True)
        fakes["login_result"] = handle
        app = make_app(root, fakes)
        app._handle_status(PORTAL, None)
        assert app._login_handle is handle
        app._on_close()
        assert app._closing is True
        assert handle.closed == 1
        assert app._poll_after_id is None
        assert app._check_after_id is None
        with pytest.raises(tk.TclError):
            root.winfo_exists()

    def test_close_without_timers_or_handle(self, root, fakes):
        app = make_app(root, fakes)
        app._poll_after_id = None
        app._check_after_id = None
        app._login_handle = None
        app._on_close()
        assert app._closing is True

    def test_show_about_opens_dialog(self, root, fakes):
        app = make_app(root, fakes)
        app.show_about()
        assert fakes["about_calls"] == [root]
        app._on_close()

    def test_menu_bar_uses_flat_titles_that_post_dropdown_menus(
        self, root, fakes, monkeypatch
    ):
        app = make_app(root, fakes)
        assert app.file_menu_button.cget("text") == "File"
        assert app.help_menu_button.cget("text") == "Help"
        assert app.file_menu_button.cget("bg") == ui.BG
        assert app.file_menu_button.cget("relief") == "flat"

        # Events only reach a mapped window.
        root.deiconify()
        root.update()
        app.file_menu_button.event_generate("<Enter>")
        root.update()
        assert app.file_menu_button.cget("bg") == ui.MENU_HOVER
        app.file_menu_button.event_generate("<Leave>")
        root.update()
        assert app.file_menu_button.cget("bg") == ui.BG

        posted = []

        class FakeMenu:
            def tk_popup(self, x, y):
                posted.append(("popup", x, y))

            def grab_release(self):
                posted.append(("release",))

        app._post_menu(FakeMenu(), app.file_menu_button)
        assert posted[0][0] == "popup"
        assert posted[1] == ("release",)

        clicked = []
        monkeypatch.setattr(
            app, "_post_menu", lambda menu, button: clicked.append((menu, button))
        )
        app.help_menu_button.event_generate("<Button-1>")
        root.update()
        assert clicked == [(app._help_menu, app.help_menu_button)]
        app._on_close()


class TestUpdates:
    """Manual and automatic update checks."""

    def test_maybe_check_updates_respects_setting(self, root, fakes, monkeypatch):
        app = make_app(root, fakes)
        calls = []
        monkeypatch.setattr(app, "_start_update_check", lambda manual: calls.append(manual))
        app.check_updates_var.set(False)
        app._maybe_check_updates()
        assert calls == []
        app.check_updates_var.set(True)
        app._maybe_check_updates()
        assert calls == [False]
        app._on_close()

    def test_check_updates_now_is_manual(self, root, fakes, monkeypatch):
        app = make_app(root, fakes)
        calls = []
        monkeypatch.setattr(app, "_start_update_check", lambda manual: calls.append(manual))
        app.check_updates_now()
        assert calls == [True]
        app._on_close()

    def test_start_update_check_guards(self, root, fakes):
        app = make_app(root, fakes)
        app._closing = True
        app._start_update_check(True)
        assert app._update_check_running is False
        app._closing = False
        app._update_check_running = True
        app._start_update_check(True)
        app._update_check_running = False
        app.check_updates_var.set(False)
        app._start_update_check(False)
        assert app._update_check_running is False
        app._on_close()

    def test_manual_update_check_success_no_update(self, root, fakes):
        app = make_app(root, fakes)
        app.check_updates_now()
        assert app.status_var.get() == "Checking for updates…"
        app._poll_events()
        assert app.status_var.get() == "Ready"
        assert app._update_check_running is False
        assert fakes["dialogs"][-1] == (
            "info",
            "No Updates",
            f"You are using the latest version ({__version__}).",
        )
        app._on_close()

    def test_manual_update_check_finds_update(self, root, fakes):
        info = UpdateInfo("9.0.0", "https://example.com/app.deb", "https://example.com/rel")
        fakes["update_result"] = info
        app = make_app(root, fakes)
        app.check_updates_now()
        app._poll_events()
        assert fakes["update_dialogs"] == [(root, info)]
        app._on_close()

    def test_manual_update_check_error_shows_warning(self, root, fakes):
        fakes["update_error"] = OSError("offline")
        app = make_app(root, fakes)
        app.check_updates_now()
        app._poll_events()
        assert app.status_var.get() == "Ready"
        assert fakes["dialogs"][-1][0] == "warning"
        assert "offline" in fakes["dialogs"][-1][2]
        app._on_close()

    def test_automatic_update_check_error_is_silent(self, root, fakes):
        fakes["update_error"] = OSError("offline")
        app = make_app(root, fakes)
        app.check_updates_var.set(True)
        app._start_update_check(False)
        app._poll_events()
        assert app._update_check_running is False
        assert fakes["dialogs"] == []
        app._on_close()

    def test_automatic_update_check_can_show_dialog(self, root, fakes):
        info = UpdateInfo("9.0.0", "https://example.com/a.deb", "https://example.com/r")
        fakes["update_result"] = info
        app = make_app(root, fakes)
        app._start_update_check(False)
        app._poll_events()
        assert fakes["update_dialogs"] == [(root, info)]
        app._on_close()

    def test_manual_result_does_not_overwrite_unrelated_status(self, root, fakes):
        app = make_app(root, fakes)
        app.status_var.set("Something else")
        app._on_update_result(True, None, None)
        assert app.status_var.get() == "Something else"
        assert fakes["dialogs"][-1][0] == "info"
        app._on_close()

    def test_update_worker_queues_result_and_error(self, root, fakes):
        info = UpdateInfo("2.0.0", "https://example.com/a.deb", "https://example.com/r")
        fakes["update_result"] = info
        app = make_app(root, fakes)
        app._update_worker(manual=True)
        tag, manual, result, error = app._events.get_nowait()
        assert (tag, manual, result, error) == ("update", True, info, None)

        fakes["update_error"] = RuntimeError("boom")
        app._update_worker(manual=False)
        tag, manual, result, error = app._events.get_nowait()
        assert tag == "update" and manual is False and result is None and error == "boom"
        app._on_close()
