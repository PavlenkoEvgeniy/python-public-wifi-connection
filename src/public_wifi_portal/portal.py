"""Captive portal detection through HTTP connectivity probes.

The module is pure Python and Tk-free. A probe asks a well-known connectivity
check endpoint what it sees: the expected response means the network is
online, a redirect or unexpected body means a captive portal is intercepting
traffic and the response points at (or is) the sign-in page, and a transport
error means the endpoint could not be reached.
"""

import http.client
import logging
import re
from dataclasses import dataclass
from enum import Enum
from typing import Callable, List, Optional, Sequence, Tuple
from urllib.parse import urljoin, urlsplit

from . import __version__
from .config import config

logger = logging.getLogger(__name__)


class NetworkState(str, Enum):
    """Outcome of a connectivity check."""

    ONLINE = "online"
    PORTAL = "portal"
    OFFLINE = "offline"


@dataclass(frozen=True)
class ProbeEndpoint:
    """A connectivity check endpoint and the response that means "online"."""

    url: str
    expected_status: int
    expected_marker: Optional[str] = None


DEFAULT_PROBES: Tuple[ProbeEndpoint, ...] = (
    ProbeEndpoint("http://connectivity-check.ubuntu.com/", 204),
    ProbeEndpoint("http://connectivitycheck.gstatic.com/generate_204", 204),
    ProbeEndpoint(
        "http://captive.apple.com/hotspot-detect.html", 200, "Success"
    ),
    ProbeEndpoint("http://detectportal.firefox.com/success.txt", 200, "success"),
)


@dataclass(frozen=True)
class HttpResult:
    """The parts of an HTTP response the probes care about."""

    status: int
    location: Optional[str]
    body: str


@dataclass(frozen=True)
class ProbeResult:
    """Result of one probe: ``online``, ``portal`` or ``failed``."""

    outcome: str
    portal_url: Optional[str] = None
    detail: str = ""


@dataclass(frozen=True)
class PortalStatus:
    """Classification of the current network connection."""

    state: NetworkState
    portal_url: Optional[str] = None
    detail: str = ""

    @property
    def is_online(self) -> bool:
        return self.state is NetworkState.ONLINE

    @property
    def needs_login(self) -> bool:
        return self.state is NetworkState.PORTAL and bool(self.portal_url)


Fetch = Callable[[str, float], HttpResult]

_META_TAG = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_HTTP_EQUIV_REFRESH = re.compile(
    r"http-equiv\s*=\s*[\"']?refresh[\"']?", re.IGNORECASE
)
_CONTENT_ATTRIBUTE = re.compile(r"content\s*=\s*[\"']([^\"']*)[\"']", re.IGNORECASE)
_URL_IN_REFRESH = re.compile(r"url\s*=\s*([^;\s]+)", re.IGNORECASE)
_REDIRECT_STATUSES = frozenset((301, 302, 303, 307, 308))


def http_get(
    url: str,
    timeout: float = config.probe_timeout_seconds,
    max_body_bytes: int = config.max_probe_body_bytes,
) -> HttpResult:
    """Perform a single HTTP GET without following redirects.

    The request bypasses environment proxies on purpose: a captive portal is
    detected on the direct link, and a stale proxy setting must not hide it.

    Raises:
        OSError: on connection, timeout or HTTP protocol errors.
        ValueError: when the URL is not an HTTP(S) URL.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"Unsupported probe URL: {url}")

    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"

    connection_class = (
        http.client.HTTPSConnection
        if parts.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_class(parts.hostname, parts.port, timeout=timeout)
    try:
        connection.request(
            "GET",
            path,
            headers={
                "User-Agent": f"PublicWifiPortal/{__version__}",
                "Cache-Control": "no-cache",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        body_bytes = response.read(max_body_bytes)
        return HttpResult(
            status=response.status,
            location=response.getheader("Location"),
            body=body_bytes.decode("utf-8", errors="replace"),
        )
    finally:
        connection.close()


def extract_meta_refresh(body: str, base_url: str) -> Optional[str]:
    """Find the target URL of a ``<meta http-equiv="refresh">`` redirect."""
    for tag in _META_TAG.findall(body):
        if not _HTTP_EQUIV_REFRESH.search(tag):
            continue
        content_match = _CONTENT_ATTRIBUTE.search(tag)
        if content_match is None:
            continue
        url_match = _URL_IN_REFRESH.search(content_match.group(1))
        if url_match:
            target = url_match.group(1).strip("'\"")
            return urljoin(base_url, target)
    return None


def probe_endpoint(
    endpoint: ProbeEndpoint,
    timeout: float = config.probe_timeout_seconds,
    fetch: Fetch = http_get,
) -> ProbeResult:
    """Run one connectivity probe against an endpoint."""
    try:
        response = fetch(endpoint.url, timeout)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        return ProbeResult("failed", detail=f"{endpoint.url}: {exc}")

    if response.status in _REDIRECT_STATUSES:
        location = response.location
        portal_url = urljoin(endpoint.url, location) if location else endpoint.url
        return ProbeResult(
            "portal",
            portal_url=portal_url,
            detail=f"{endpoint.url}: HTTP {response.status} redirect",
        )

    marker_ok = (
        endpoint.expected_marker is None
        or endpoint.expected_marker in response.body
    )
    if response.status == endpoint.expected_status and marker_ok:
        return ProbeResult(
            "online", detail=f"{endpoint.url}: HTTP {response.status}"
        )

    portal_url = extract_meta_refresh(response.body, endpoint.url) or endpoint.url
    return ProbeResult(
        "portal",
        portal_url=portal_url,
        detail=f"{endpoint.url}: HTTP {response.status} unexpected response",
    )


def detect_portal(
    probes: Sequence[ProbeEndpoint] = DEFAULT_PROBES,
    timeout: float = config.probe_timeout_seconds,
    fetch: Fetch = http_get,
) -> PortalStatus:
    """Classify the current network as online, portal-required or offline.

    Any probe that receives its expected answer proves the network is online.
    Otherwise the first probe answered by a portal supplies the sign-in URL.
    If no probe answered at all, the network is considered offline.
    """
    portal_result: Optional[ProbeResult] = None
    errors: List[str] = []

    for endpoint in probes:
        result = probe_endpoint(endpoint, timeout=timeout, fetch=fetch)
        if result.outcome == "online":
            return PortalStatus(NetworkState.ONLINE, detail=result.detail)
        if result.outcome == "portal":
            if portal_result is None:
                portal_result = result
        else:
            errors.append(result.detail)

    if portal_result is not None:
        return PortalStatus(
            NetworkState.PORTAL,
            portal_url=portal_result.portal_url,
            detail=portal_result.detail,
        )

    detail = "; ".join(errors) if errors else "no probe endpoints configured"
    return PortalStatus(NetworkState.OFFLINE, detail=detail)
