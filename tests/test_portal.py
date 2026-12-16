"""Tests for captive portal detection."""

import http.client

import pytest

from public_wifi_portal import portal
from public_wifi_portal.portal import (
    HttpResult,
    NetworkState,
    PortalStatus,
    ProbeEndpoint,
    ProbeResult,
    detect_portal,
    extract_meta_refresh,
    http_get,
    probe_endpoint,
)


class TestHttpGet:
    """http_get performs one direct HTTP(S) GET without following redirects."""

    def test_http_request_uses_path_query_and_headers(self, monkeypatch):
        recorded = {}

        class FakeResponse:
            status = 302
            def getheader(self, name):
                assert name == "Location"
                return "https://portal.example/login"

            def read(self, amount):
                recorded["max"] = amount
                return b"hello"

        class FakeConnection:
            def __init__(self, host, port, timeout):
                recorded.update(host=host, port=port, timeout=timeout)
                recorded["closed"] = False

            def request(self, method, path, headers):
                recorded.update(method=method, path=path, headers=headers)

            def getresponse(self):
                return FakeResponse()

            def close(self):
                recorded["closed"] = True

        monkeypatch.setattr(portal.http.client, "HTTPConnection", FakeConnection)

        result = http_get("http://probe.example/check?x=1", timeout=3.0, max_body_bytes=10)

        assert result == HttpResult(302, "https://portal.example/login", "hello")
        assert recorded["host"] == "probe.example"
        assert recorded["port"] is None
        assert recorded["timeout"] == 3.0
        assert recorded["method"] == "GET"
        assert recorded["path"] == "/check?x=1"
        assert recorded["max"] == 10
        assert recorded["closed"] is True
        assert recorded["headers"]["Cache-Control"] == "no-cache"
        assert recorded["headers"]["Connection"] == "close"

    def test_https_uses_https_connection_and_default_path(self, monkeypatch):
        used = {}

        class FakeResponse:
            status = 200
            def getheader(self, name):
                return None

            def read(self, amount):
                return b"ok"

        class FakeConnection:
            def __init__(self, host, port, timeout):
                used["host"] = host

            def request(self, method, path, headers):
                used["path"] = path

            def getresponse(self):
                return FakeResponse()

            def close(self):
                used["closed"] = True

        monkeypatch.setattr(portal.http.client, "HTTPSConnection", FakeConnection)

        result = http_get("https://probe.example")

        assert result == HttpResult(200, None, "ok")
        assert used == {"host": "probe.example", "path": "/", "closed": True}

    @pytest.mark.parametrize("url", ["ftp://example/x", "not a url", "http:///missing-host"])
    def test_rejects_non_http_urls(self, url):
        with pytest.raises(ValueError):
            http_get(url)


class TestExtractMetaRefresh:
    """Meta refresh targets are extracted and resolved against the probe URL."""

    def test_finds_relative_target(self):
        body = '<html><head><meta http-equiv="refresh" content="0; url=/login?x=1"></head></html>'
        assert extract_meta_refresh(body, "http://10.0.0.1/generate_204") == (
            "http://10.0.0.1/login?x=1"
        )

    def test_finds_target_with_attributes_in_any_order(self):
        body = "<meta content='0;URL=https://portal.example/auth' http-equiv=refresh>"
        assert extract_meta_refresh(body, "http://probe/") == "https://portal.example/auth"

    def test_ignores_unrelated_meta_tags(self):
        body = '<meta name="viewport" content="width=device-width"><meta http-equiv="refresh">'
        assert extract_meta_refresh(body, "http://probe/") is None

    def test_ignores_refresh_without_url(self):
        body = '<meta http-equiv="refresh" content="5">'
        assert extract_meta_refresh(body, "http://probe/") is None

    def test_ignores_non_refresh_meta_with_content(self):
        body = '<meta http-equiv="x" content="url=/login">'
        assert extract_meta_refresh(body, "http://probe/") is None


class TestProbeEndpoint:
    """One probe classifies the response of a single endpoint."""

    def test_expected_status_without_marker_is_online(self):
        endpoint = ProbeEndpoint("http://probe/generate_204", 204)
        result = probe_endpoint(
            endpoint, fetch=lambda url, timeout: HttpResult(204, None, "")
        )
        assert result.outcome == "online"
        assert result.portal_url is None
        assert "204" in result.detail

    def test_expected_status_and_marker_is_online(self):
        endpoint = ProbeEndpoint("http://probe/success.txt", 200, "success")
        result = probe_endpoint(
            endpoint, fetch=lambda url, timeout: HttpResult(200, None, "success\n")
        )
        assert result.outcome == "online"

    def test_missing_marker_is_portal_at_probe_url(self):
        endpoint = ProbeEndpoint("http://probe/success.txt", 200, "success")
        result = probe_endpoint(
            endpoint, fetch=lambda url, timeout: HttpResult(200, None, "<html>login</html>")
        )
        assert result == ProbeResult(
            "portal",
            portal_url="http://probe/success.txt",
            detail="http://probe/success.txt: HTTP 200 unexpected response",
        )

    @pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
    def test_redirect_uses_location_header(self, status):
        endpoint = ProbeEndpoint("http://probe/check", 204)
        result = probe_endpoint(
            endpoint,
            fetch=lambda url, timeout: HttpResult(
                status, "https://portal.example/login", ""
            ),
        )
        assert result.outcome == "portal"
        assert result.portal_url == "https://portal.example/login"
        assert f"HTTP {status} redirect" in result.detail

    def test_relative_location_is_resolved(self):
        endpoint = ProbeEndpoint("http://10.0.0.1/check", 204)
        result = probe_endpoint(
            endpoint,
            fetch=lambda url, timeout: HttpResult(302, "/login", ""),
        )
        assert result.portal_url == "http://10.0.0.1/login"

    def test_redirect_without_location_uses_probe_url(self):
        endpoint = ProbeEndpoint("http://probe/check", 204)
        result = probe_endpoint(
            endpoint,
            fetch=lambda url, timeout: HttpResult(302, None, ""),
        )
        assert result.portal_url == "http://probe/check"

    def test_unexpected_body_with_meta_refresh_uses_target(self):
        endpoint = ProbeEndpoint("http://probe/check", 204)
        body = '<meta http-equiv="refresh" content="0; url=https://portal.example/wifi">'
        result = probe_endpoint(
            endpoint,
            fetch=lambda url, timeout: HttpResult(200, None, body),
        )
        assert result.outcome == "portal"
        assert result.portal_url == "https://portal.example/wifi"

    @pytest.mark.parametrize(
        "error",
        [
            OSError("network unreachable"),
            http.client.HTTPException("bad response"),
            ValueError("bad url"),
        ],
    )
    def test_transport_errors_are_failed(self, error):
        endpoint = ProbeEndpoint("http://probe/check", 204)

        def broken_fetch(url, timeout):
            raise error

        result = probe_endpoint(endpoint, fetch=broken_fetch)
        assert result.outcome == "failed"
        assert endpoint.url in result.detail


class TestDetectPortal:
    """Aggregation of several probes into a network state."""

    @staticmethod
    def _status_fetch(responses):
        calls = []

        def fetch(url, timeout):
            calls.append(url)
            response = responses[url]
            if isinstance(response, Exception):
                raise response
            return response

        return fetch, calls

    def test_any_expected_response_means_online_and_stops(self):
        probes = (
            ProbeEndpoint("http://a/", 204),
            ProbeEndpoint("http://b/", 204),
        )
        fetch, calls = self._status_fetch(
            {"http://a/": HttpResult(204, None, ""), "http://b/": HttpResult(204, None, "")}
        )
        status = detect_portal(probes=probes, fetch=fetch)
        assert status.state is NetworkState.ONLINE
        assert status.is_online
        assert calls == ["http://a/"]

    def test_failed_then_online_is_online(self):
        probes = (
            ProbeEndpoint("http://a/", 204),
            ProbeEndpoint("http://b/", 204),
        )
        fetch, calls = self._status_fetch(
            {"http://a/": OSError("down"), "http://b/": HttpResult(204, None, "")}
        )
        status = detect_portal(probes=probes, fetch=fetch)
        assert status.state is NetworkState.ONLINE
        assert calls == ["http://a/", "http://b/"]

    def test_first_portal_response_supplies_url(self):
        probes = (
            ProbeEndpoint("http://a/", 204),
            ProbeEndpoint("http://b/", 204),
            ProbeEndpoint("http://c/", 204),
        )
        fetch, _ = self._status_fetch(
            {
                "http://a/": OSError("down"),
                "http://b/": HttpResult(302, "http://portal.example/login", ""),
                "http://c/": HttpResult(200, None, "another portal"),
            }
        )
        status = detect_portal(probes=probes, fetch=fetch)
        assert status.state is NetworkState.PORTAL
        assert status.portal_url == "http://portal.example/login"
        assert status.needs_login

    def test_all_failed_is_offline_with_joined_details(self):
        probes = (
            ProbeEndpoint("http://a/", 204),
            ProbeEndpoint("http://b/", 204),
        )
        fetch, _ = self._status_fetch(
            {"http://a/": OSError("down"), "http://b/": OSError("timeout")}
        )
        status = detect_portal(probes=probes, fetch=fetch)
        assert status.state is NetworkState.OFFLINE
        assert "http://a/" in status.detail
        assert "http://b/" in status.detail
        assert not status.is_online
        assert not status.needs_login

    def test_no_probes_is_offline(self):
        status = detect_portal(probes=(), fetch=lambda url, timeout: HttpResult(204, None, ""))
        assert status.state is NetworkState.OFFLINE
        assert status.detail == "no probe endpoints configured"


class TestPortalStatus:
    """Properties on PortalStatus."""

    def test_portal_without_url_does_not_need_login(self):
        status = PortalStatus(NetworkState.PORTAL, portal_url=None)
        assert not status.needs_login

    def test_default_detail(self):
        status = PortalStatus(NetworkState.ONLINE)
        assert status.detail == ""
