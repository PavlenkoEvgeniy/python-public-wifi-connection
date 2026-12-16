"""Open the portal sign-in page in WebKit2GTK or the default browser.

The embedded login window is an optional capability: it needs the system
Python with PyGObject and WebKit2GTK. When it is missing, the page opens in
the user's default browser instead.
"""

import logging
import os
import shutil
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from typing import Callable, Optional

from .config import config

logger = logging.getLogger(__name__)

_CHECK_CODE = (
    "import gi; gi.require_version('Gtk', '3.0'); "
    "gi.require_version('WebKit2', '4.1'); "
    "from gi.repository import Gtk, WebKit2"
)

_AVAILABLE_CACHE: Optional[bool] = None


@dataclass
class LoginHandle:
    """An opened sign-in page: embedded WebKit window, browser or failure."""

    kind: str
    url: str = ""
    process: Optional[subprocess.Popen] = None

    def is_running(self) -> bool:
        """True while the embedded login window process is alive."""
        return self.process is not None and self.process.poll() is None

    def close(self) -> None:
        """Close the embedded login window, if it is still running."""
        if self.is_running():
            try:
                self.process.terminate()
            except OSError as exc:
                logger.debug("Could not close the login window: %s", exc)


def is_web_url(url: object) -> bool:
    """Only http(s) URLs may be opened in a browser or webview."""
    return isinstance(url, str) and url.startswith(("http://", "https://"))


def get_webview_script_path() -> str:
    """Absolute path to the standalone WebKit helper script."""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "public_wifi_portal", "webview.py")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "webview.py")


def system_python() -> str:
    """The system interpreter that provides PyGObject on Ubuntu."""
    if os.path.exists("/usr/bin/python3"):
        return "/usr/bin/python3"
    return shutil.which("python3") or "python3"


def check_embedded_webview(
    python: Optional[str] = None,
    runner: Callable = subprocess.run,
) -> bool:
    """Ask the system Python whether Gtk and WebKit2 can be imported."""
    command = [python or system_python(), "-c", _CHECK_CODE]
    try:
        result = runner(
            command,
            capture_output=True,
            text=True,
            timeout=config.login_ready_timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.info("Embedded webview check failed: %s", exc)
        return False
    return result.returncode == 0


def embedded_webview_available() -> bool:
    """Cached check for the optional embedded WebKit login window."""
    global _AVAILABLE_CACHE
    if _AVAILABLE_CACHE is None:
        _AVAILABLE_CACHE = check_embedded_webview()
    return _AVAILABLE_CACHE


def reset_webview_cache() -> None:
    """Forget the cached WebKit availability (used by tests)."""
    global _AVAILABLE_CACHE
    _AVAILABLE_CACHE = None


def launch_webview(
    url: str,
    title: str,
    popen: Callable = subprocess.Popen,
    python: Optional[str] = None,
) -> LoginHandle:
    """Start the WebKit helper process for a sign-in page."""
    command = [
        python or system_python(),
        get_webview_script_path(),
        url,
        title,
    ]
    try:
        process = popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        logger.warning("Could not start the embedded login window: %s", exc)
        return LoginHandle("failed", url=url)
    return LoginHandle("webview", url=url, process=process)


def open_login_page(
    url: str,
    title: str,
    *,
    available: Optional[bool] = None,
    popen: Callable = subprocess.Popen,
    browser_open: Callable = webbrowser.open,
) -> LoginHandle:
    """Open the sign-in page in the embedded window or the default browser."""
    if not is_web_url(url):
        logger.warning("Refusing to open a non-HTTP URL: %s", url)
        return LoginHandle("failed", url=url)

    if available is None:
        available = embedded_webview_available()
    if available:
        return launch_webview(url, title, popen=popen)

    if browser_open(url):
        return LoginHandle("browser", url=url)
    logger.warning("Could not open the sign-in page: %s", url)
    return LoginHandle("failed", url=url)


def open_in_browser(
    url: str,
    browser_open: Callable = webbrowser.open,
) -> bool:
    """Open an http(s) URL in the default browser."""
    if not is_web_url(url):
        logger.warning("Refusing to open a non-HTTP URL: %s", url)
        return False
    if not browser_open(url):
        logger.warning("Could not open the URL in a browser: %s", url)
        return False
    return True
