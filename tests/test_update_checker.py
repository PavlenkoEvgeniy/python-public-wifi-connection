"""Tests for the optional GitHub update check."""

import json

import pytest

from public_wifi_portal import update_checker

ASSETS = [
    {
        "name": "PublicWifiPortal-9.0.0-linux-amd64.deb",
        "browser_download_url": "https://example.com/linux.deb",
    },
    {
        "name": "PublicWifiPortal-9.0.0-linux-x86_64.rpm",
        "browser_download_url": "https://example.com/linux.rpm",
    },
]


def _payload(tag="v9.0.0", html_url="https://github.com/release", assets=ASSETS):
    return {"tag_name": tag, "html_url": html_url, "assets": assets}


class TestVersionComparison:
    """Numeric versions beat string comparison."""

    def test_parses_prefixed_versions(self):
        assert update_checker.parse_version("v1.4.0") == (1, 4, 0)
        assert update_checker.parse_version("release-2.0") == (2, 0)

    def test_unparsable_versions(self):
        assert update_checker.parse_version("") is None
        assert update_checker.parse_version("latest") is None

    def test_detects_newer_versions(self):
        assert update_checker.is_newer("1.4.0", "1.3.0")
        assert update_checker.is_newer("v1.10.0", "1.9.9")

    def test_equal_and_older_are_not_newer(self):
        assert not update_checker.is_newer("1.3.0", "1.3.0")
        assert not update_checker.is_newer("1.2.9", "1.3.0")
        assert not update_checker.is_newer("latest", "1.3.0")


class TestLinuxPackageKind:
    """Linux installers are chosen for the running distribution family."""

    @staticmethod
    def _os_release(tmp_path, content):
        path = tmp_path / "os-release"
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_ubuntu_is_deb(self, tmp_path):
        path = self._os_release(tmp_path, 'NAME="Ubuntu"\nID=ubuntu\nID_LIKE=debian\n')
        assert update_checker.linux_package_kind(path) == "deb"

    def test_rpm_family(self, tmp_path):
        path = self._os_release(tmp_path, 'ID="fedora"\n')
        assert update_checker.linux_package_kind(path) == "rpm"

    def test_unknown_distro_uses_available_tools(self, tmp_path):
        path = self._os_release(tmp_path, "ID=unknown\n")
        assert update_checker.linux_package_kind(path, which=lambda name: "/bin/apt-get" if name == "apt-get" else None) == "deb"
        assert update_checker.linux_package_kind(path, which=lambda name: "/bin/dnf" if name == "dnf" else None) == "rpm"

    def test_no_os_release_and_no_tools_defaults_to_deb(self, tmp_path):
        assert update_checker.linux_package_kind(str(tmp_path / "missing"), which=lambda name: None) == "deb"


class TestDownloadSelection:
    """The direct link points at the installer for the running distribution."""

    def test_picks_deb_and_rpm(self):
        assert (
            update_checker.pick_download_url(ASSETS, package_kind="deb")
            == "https://example.com/linux.deb"
        )
        assert (
            update_checker.pick_download_url(ASSETS, package_kind="rpm")
            == "https://example.com/linux.rpm"
        )

    def test_falls_back_to_the_other_package_type(self):
        only_rpm = [ASSETS[1]]
        assert (
            update_checker.pick_download_url(only_rpm, package_kind="deb")
            == "https://example.com/linux.rpm"
        )

    def test_falls_back_to_first_linux_asset(self):
        assets = [
            {
                "name": "PublicWifiPortal-9.0.0-linux.tar.gz",
                "browser_download_url": "https://example.com/linux.tar.gz",
            }
        ]
        assert (
            update_checker.pick_download_url(assets, package_kind="deb")
            == "https://example.com/linux.tar.gz"
        )

    def test_ignores_insecure_and_malformed_assets(self):
        assets = [
            "not a dict",
            {"name": "windows.exe", "browser_download_url": "https://example.com/windows.exe"},
            {"name": "PublicWifiPortal-linux.deb", "browser_download_url": "http://insecure/linux.deb"},
        ]
        assert (
            update_checker.pick_download_url(assets, package_kind="deb")
            == update_checker.RELEASES_PAGE
        )

    def test_non_list_assets_fall_back_to_release_page(self):
        assert (
            update_checker.pick_download_url(None, package_kind="deb")
            == update_checker.RELEASES_PAGE
        )

    def test_default_package_kind_is_detected(self, monkeypatch):
        monkeypatch.setattr(update_checker, "linux_package_kind", lambda: "rpm")
        assert (
            update_checker.pick_download_url(ASSETS)
            == "https://example.com/linux.rpm"
        )


class TestParseLatestRelease:
    """GitHub release payload parsing."""

    def test_returns_update_for_newer_release(self):
        info = update_checker.parse_latest_release(
            _payload(), current_version="1.0.0", package_kind="deb"
        )
        assert info == update_checker.UpdateInfo(
            version="9.0.0",
            download_url="https://example.com/linux.deb",
            release_url="https://github.com/release",
        )

    def test_non_dict_payload_is_none(self):
        assert update_checker.parse_latest_release([]) is None

    def test_missing_tag_is_none(self):
        assert update_checker.parse_latest_release({"assets": ASSETS}) is None

    def test_older_and_equal_releases_are_none(self):
        assert update_checker.parse_latest_release(_payload(tag="v1.0.0"), current_version="1.0.0") is None
        assert update_checker.parse_latest_release(_payload(tag="v0.9.0"), current_version="1.0.0") is None

    def test_tag_without_version_number_is_none(self):
        payload = _payload(tag="latest", assets=[])
        assert update_checker.parse_latest_release(
            payload, current_version="0.0.0", package_kind="deb"
        ) is None

    def test_insecure_release_url_falls_back(self):
        payload = _payload(html_url="http://insecure/release", assets=[])
        info = update_checker.parse_latest_release(payload, current_version="1.0.0", package_kind="deb")
        assert info.release_url == update_checker.RELEASES_PAGE


class TestFetchAndCheck:
    """Network fetch and end-to-end check."""

    def test_fetch_parses_json_object(self, monkeypatch):
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, amount):
                captured["amount"] = amount
                return json.dumps({"tag_name": "v2.0.0"}).encode()

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = request.headers
            captured["timeout"] = timeout
            return FakeResponse()

        monkeypatch.setattr(update_checker.urllib.request, "urlopen", fake_urlopen)
        payload = update_checker.fetch_latest_release(timeout=2.0)
        assert payload == {"tag_name": "v2.0.0"}
        assert captured["url"] == update_checker.LATEST_RELEASE_API
        assert captured["timeout"] == 2.0
        assert captured["amount"] == update_checker.MAX_RESPONSE_BYTES
        assert "PublicWifiPortal/" in captured["headers"]["User-agent"]

    def test_fetch_rejects_non_object(self, monkeypatch):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, amount):
                return b"[]"

        monkeypatch.setattr(
            update_checker.urllib.request,
            "urlopen",
            lambda request, timeout: FakeResponse(),
        )
        with pytest.raises(ValueError):
            update_checker.fetch_latest_release()

    def test_check_for_update_combines_fetch_and_parse(self, monkeypatch):
        monkeypatch.setattr(
            update_checker,
            "fetch_latest_release",
            lambda timeout: _payload(),
        )
        info = update_checker.check_for_update(package_kind="deb")
        assert info.version == "9.0.0"
