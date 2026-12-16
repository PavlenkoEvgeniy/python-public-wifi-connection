"""Application configuration and constants."""

import os
import sys
from dataclasses import dataclass


@dataclass
class AppConfig:
    """Application configuration shared by the UI and the network layer."""

    name: str = "Public Wi-Fi Portal"
    version: str = "1.0.0"
    default_language: str = "en"
    default_auto_open: bool = True
    default_check_updates: bool = True
    window_width: int = 760
    window_height: int = 520
    min_window_width: int = 640
    min_window_height: int = 480

    # Polling: how often the UI processes worker events and re-checks the network.
    poll_interval_ms: int = 100
    check_interval_ms: int = 5000
    online_check_interval_ms: int = 15000
    update_check_startup_delay_ms: int = 1500

    # Network probes
    probe_timeout_seconds: float = 4.0
    max_probe_body_bytes: int = 65536
    max_http_redirects: int = 0

    # Login window
    login_ready_timeout_seconds: float = 8.0
    webview_window_width: int = 1000
    webview_window_height: int = 720


def get_app_dir() -> str:
    """Get the application directory (works for script and frozen builds)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(relative_path: str) -> str:
    """Get an absolute path to a resource (works with PyInstaller)."""
    base_path = getattr(sys, "_MEIPASS", None)
    if not base_path:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# Global config instance
config = AppConfig()
