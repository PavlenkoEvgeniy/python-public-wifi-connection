"""Read the current Wi-Fi connection name and interface via NetworkManager.

This is informational only: portal detection does not depend on nmcli, and a
missing or failing NetworkManager simply leaves the Wi-Fi line empty.
"""

import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

logger = logging.getLogger(__name__)

Runner = Callable[[Sequence[str]], Optional[str]]


@dataclass(frozen=True)
class WifiConnection:
    """The active Wi-Fi interface and its SSID (empty when unknown)."""

    interface: str
    ssid: str = ""


def _split_nmcli(line: str) -> List[str]:
    """Split a terse ``nmcli -t`` line, honouring backslash escapes."""
    fields: List[str] = []
    current: List[str] = []
    escaped = False
    for character in line:
        if escaped:
            current.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(character)
    if escaped:
        current.append("\\")
    fields.append("".join(current))
    return fields


def parse_nmcli_wifi(device_output: str, wifi_output: str) -> Optional[WifiConnection]:
    """Pick the connected Wi-Fi device and its active SSID from nmcli output."""
    interface: Optional[str] = None
    for line in device_output.splitlines():
        fields = _split_nmcli(line)
        if (
            len(fields) >= 3
            and fields[1] == "wifi"
            and fields[2].startswith("connected")
        ):
            interface = fields[0]
            break

    if interface is None:
        return None

    ssid = ""
    for line in wifi_output.splitlines():
        fields = _split_nmcli(line)
        if len(fields) >= 2 and fields[0].strip() == "*":
            ssid = fields[1]
            break
    return WifiConnection(interface=interface, ssid=ssid)


def parse_iwgetid(output: str) -> Optional[WifiConnection]:
    """Parse ``iwgetid`` output (with or without ``-r``)."""
    text = output.strip()
    if not text:
        return None
    if "ESSID:" in text:
        parts = text.split(None, 1)
        interface = parts[0]
        match = re.search(r'ESSID:"?(.*?)"?$', parts[1] if len(parts) > 1 else "")
        ssid = match.group(1) if match else ""
        if not ssid:
            return None
        return WifiConnection(interface=interface, ssid=ssid)
    return WifiConnection(interface="wifi", ssid=text)


def _run_command(args: Sequence[str], timeout: float = 3.0) -> Optional[str]:
    """Run a command and return stdout, or None on any failure."""
    try:
        completed = subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


def get_wifi_connection(runner: Runner = _run_command) -> Optional[WifiConnection]:
    """Return the active Wi-Fi connection, or None when it cannot be read."""
    device_output = runner(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"])
    if device_output is not None:
        wifi_output = runner(
            [
                "nmcli",
                "-t",
                "-f",
                "IN-USE,SSID",
                "device",
                "wifi",
                "list",
                "--rescan",
                "no",
            ]
        )
        connection = parse_nmcli_wifi(device_output, wifi_output or "")
        if connection is not None and connection.ssid:
            return connection
        if connection is not None:
            iw_output = runner(["iwgetid", "-r"])
            if iw_output and iw_output.strip():
                return WifiConnection(connection.interface, iw_output.strip())
            return connection

    iw_output = runner(["iwgetid"])
    if iw_output:
        return parse_iwgetid(iw_output)
    return None
