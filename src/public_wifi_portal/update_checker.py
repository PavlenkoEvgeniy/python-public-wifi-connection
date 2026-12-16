"""Optional check for a newer GitHub release at every startup.

The module is pure Python and Tk-free: the UI runs it in a worker thread and
opens the chosen download URL through the operating system's default browser.
Network access happens only when ``check_for_update()`` is called, never at
import time.
"""

import json
import logging
import re
import shutil
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional, Tuple

from . import __version__

logger = logging.getLogger(__name__)

REPOSITORY = "PavlenkoEvgeniy/python-public-wifi-connection"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"

REQUEST_TIMEOUT_SECONDS = 6
MAX_RESPONSE_BYTES = 1_000_000

_VERSION_PATTERN = re.compile(r"(\d+(?:\.\d+)*)")

_DEB_DISTROS = {
    "debian",
    "ubuntu",
    "linuxmint",
    "pop",
    "elementary",
    "zorin",
}
_RPM_DISTROS = {
    "fedora",
    "rhel",
    "centos",
    "rocky",
    "almalinux",
    "opensuse",
    "opensuse-leap",
    "opensuse-tumbleweed",
    "suse",
    "amzn",
}


@dataclass(frozen=True)
class UpdateInfo:
    """A newer release and the download link for the current platform."""

    version: str
    download_url: str
    release_url: str


def parse_version(text: str) -> Optional[Tuple[int, ...]]:
    """Extract the first dotted numeric version from a tag or version string."""
    match = _VERSION_PATTERN.search(text or "")
    if match is None:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str = __version__) -> bool:
    """Return True when ``candidate`` is a strictly newer numeric version."""
    newer = parse_version(candidate)
    current_version = parse_version(current)
    if newer is None or current_version is None:
        return False
    return newer > current_version


def linux_package_kind(
    os_release: str = "/etc/os-release",
    which=shutil.which,
) -> str:
    """Return ``deb`` or ``rpm`` for the running Linux distribution."""
    identifiers = set()
    try:
        with open(os_release, encoding="utf-8") as handle:
            for line in handle:
                key, _, value = line.partition("=")
                if key in ("ID", "ID_LIKE"):
                    identifiers.update(value.strip().strip('"').lower().split())
    except OSError:
        pass

    if identifiers & _DEB_DISTROS:
        return "deb"
    if identifiers & _RPM_DISTROS:
        return "rpm"
    if which("apt-get") or which("dpkg"):
        return "deb"
    if which("dnf") or which("yum") or which("zypper") or which("rpm"):
        return "rpm"
    return "deb"


def pick_download_url(
    assets: Any,
    release_url: str = RELEASES_PAGE,
    package_kind: Optional[str] = None,
) -> str:
    """Pick the direct Linux installer URL, or the release page as fallback."""
    matches = []
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name", "")).lower()
            url = asset.get("browser_download_url")
            if (
                "linux" in name
                and isinstance(url, str)
                and url.startswith("https://")
            ):
                matches.append((name, url))

    if not matches:
        return release_url

    kind = package_kind or linux_package_kind()
    for suffix in ("." + kind, ".deb", ".rpm"):
        for name, url in matches:
            if name.endswith(suffix):
                return url
    return matches[0][1]


def parse_latest_release(
    payload: Any,
    current_version: str = __version__,
    package_kind: Optional[str] = None,
) -> Optional[UpdateInfo]:
    """Turn a GitHub ``releases/latest`` payload into UpdateInfo.

    Returns None when the payload is malformed or the release is not newer.
    """
    if not isinstance(payload, dict):
        return None

    tag = payload.get("tag_name")
    if not isinstance(tag, str) or not is_newer(tag, current_version):
        return None

    match = _VERSION_PATTERN.search(tag)
    assert match is not None  # is_newer() already validated the tag
    version = match.group(1)

    release_url = payload.get("html_url")
    if not isinstance(release_url, str) or not release_url.startswith("https://"):
        release_url = RELEASES_PAGE

    return UpdateInfo(
        version=version,
        download_url=pick_download_url(
            payload.get("assets"),
            release_url=release_url,
            package_kind=package_kind,
        ),
        release_url=release_url,
    )


def fetch_latest_release(timeout: float = REQUEST_TIMEOUT_SECONDS) -> dict:
    """Fetch the latest release metadata from the GitHub API.

    Raises:
        OSError: on network or HTTP errors.
        ValueError: when the response is not a JSON object.
    """
    request = urllib.request.Request(
        LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"PublicWifiPortal/{__version__}",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read(MAX_RESPONSE_BYTES)

    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("the release payload is not an object")
    return payload


def check_for_update(
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    package_kind: Optional[str] = None,
) -> Optional[UpdateInfo]:
    """Run one network check and return update information when available."""
    payload = fetch_latest_release(timeout=timeout)
    return parse_latest_release(payload, package_kind=package_kind)
