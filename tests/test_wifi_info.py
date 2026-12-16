"""Tests for reading the active Wi-Fi connection via nmcli/iwgetid."""

import subprocess

from public_wifi_portal import wifi_info
from public_wifi_portal.wifi_info import (
    WifiConnection,
    _run_command,
    _split_nmcli,
    get_wifi_connection,
    parse_iwgetid,
    parse_nmcli_wifi,
)

DEVICE_CONNECTED = (
    "wlp2s0:wifi:connected:Home\\:Net\n"
    "lo:loopback:connected (externally):lo\n"
)
DEVICE_WIFI_DISCONNECTED = "wlp2s0:wifi:disconnected:\neth0:ethernet:unavailable:\n"
WIFI_ACTIVE = " :Other:40\n*:Home\\:Net:80\n"


class TestSplitNmcli:
    """Terse nmcli fields use backslash escapes."""

    def test_plain_fields(self):
        assert _split_nmcli("a:b:c") == ["a", "b", "c"]

    def test_escaped_colon_and_backslash(self):
        assert _split_nmcli(r"wlp2s0:Home\:Net:80") == ["wlp2s0", "Home:Net", "80"]
        assert _split_nmcli(r"a:b\\c") == ["a", "b\\c"]

    def test_trailing_backslash_is_kept(self):
        assert _split_nmcli("a:b\\") == ["a", "b\\"]


class TestParseNmcliWifi:
    """Picking the connected Wi-Fi device and the active SSID."""

    def test_connected_wifi_and_active_ssid(self):
        assert parse_nmcli_wifi(DEVICE_CONNECTED, WIFI_ACTIVE) == WifiConnection(
            "wlp2s0", "Home:Net"
        )

    def test_connected_wifi_without_active_ssid(self):
        assert parse_nmcli_wifi(DEVICE_CONNECTED, " :Other:40\n") == WifiConnection(
            "wlp2s0", ""
        )

    def test_short_device_lines_are_ignored(self):
        assert parse_nmcli_wifi("broken\n" + DEVICE_CONNECTED, WIFI_ACTIVE) == WifiConnection(
            "wlp2s0", "Home:Net"
        )

    def test_no_connected_wifi(self):
        assert parse_nmcli_wifi(DEVICE_WIFI_DISCONNECTED, WIFI_ACTIVE) is None

    def test_active_line_short_is_ignored(self):
        assert parse_nmcli_wifi(DEVICE_CONNECTED, "*\n :Other:40\n") == WifiConnection(
            "wlp2s0", ""
        )


class TestParseIwgetid:
    """Fallback parsing of iwgetid output."""

    def test_default_output(self):
        assert parse_iwgetid('wlp2s0    ESSID:"Home Net"\n') == WifiConnection(
            "wlp2s0", "Home Net"
        )

    def test_raw_output(self):
        assert parse_iwgetid("Home Net\n") == WifiConnection("wifi", "Home Net")

    def test_empty_output(self):
        assert parse_iwgetid("  \n") is None

    def test_essid_without_value(self):
        assert parse_iwgetid('wlp2s0    ESSID:""\n') is None

    def test_essid_line_without_interface(self):
        assert parse_iwgetid("ESSID:") is None


class TestRunCommand:
    """Subprocess wrapper hides every failure behind None."""

    def test_success_returns_stdout(self, monkeypatch):
        def fake_run(args, **kwargs):
            assert args == ["nmcli"]
            return subprocess.CompletedProcess(args, 0, stdout="out\n", stderr="")

        monkeypatch.setattr(wifi_info.subprocess, "run", fake_run)
        assert _run_command(["nmcli"]) == "out\n"

    def test_nonzero_returns_none(self, monkeypatch):
        monkeypatch.setattr(
            wifi_info.subprocess,
            "run",
            lambda args, **kwargs: subprocess.CompletedProcess(args, 1, stdout="x", stderr=""),
        )
        assert _run_command(["nmcli"]) is None

    def test_missing_binary_returns_none(self, monkeypatch):
        def raise_oserror(args, **kwargs):
            raise OSError("not found")

        monkeypatch.setattr(wifi_info.subprocess, "run", raise_oserror)
        assert _run_command(["nmcli"]) is None

    def test_timeout_returns_none(self, monkeypatch):
        def raise_timeout(args, **kwargs):
            raise subprocess.TimeoutExpired(args, 1)

        monkeypatch.setattr(wifi_info.subprocess, "run", raise_timeout)
        assert _run_command(["nmcli"]) is None


class TestGetWifiConnection:
    """Combining nmcli and iwgetid fallbacks."""

    def test_nmcli_gives_ssid(self):
        calls = []

        def runner(args):
            calls.append(args)
            if args[0] == "nmcli" and "wifi" not in args:
                return DEVICE_CONNECTED
            return WIFI_ACTIVE

        assert get_wifi_connection(runner) == WifiConnection("wlp2s0", "Home:Net")
        assert [c[0] for c in calls] == ["nmcli", "nmcli"]

    def test_nmcli_without_ssid_asks_iwgetid_raw(self):
        def runner(args):
            if args[0] == "iwgetid":
                return "Home:Net\n"
            if "wifi" in args:
                return ""
            return DEVICE_CONNECTED

        assert get_wifi_connection(runner) == WifiConnection("wlp2s0", "Home:Net")

    def test_nmcli_without_ssid_and_empty_iwgetid_keeps_connection(self):
        def runner(args):
            if args[0] == "iwgetid":
                return " \n"
            if "wifi" in args:
                return ""
            return DEVICE_CONNECTED

        assert get_wifi_connection(runner) == WifiConnection("wlp2s0", "")

    def test_nmcli_device_failure_falls_back_to_iwgetid(self):
        def runner(args):
            if args[0] == "nmcli":
                return None
            return 'wlan0    ESSID:"Cafe"\n'

        assert get_wifi_connection(runner) == WifiConnection("wlan0", "Cafe")

    def test_no_wifi_device_falls_back_to_iwgetid(self):
        def runner(args):
            if args[0] == "nmcli":
                return DEVICE_WIFI_DISCONNECTED if "device" in args else ""
            return "Cafe\n"

        assert get_wifi_connection(runner) == WifiConnection("wifi", "Cafe")

    def test_everything_fails(self):
        assert get_wifi_connection(lambda args: None) is None
