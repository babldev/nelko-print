"""Bluetooth Classic RFCOMM discovery and streaming for Nelko thermal printers."""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass

MAC_RE = re.compile(r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})")
NELKO_NAME_PATTERNS = ("PL70", "NELKO")


@dataclass(frozen=True)
class BluetoothDevice:
    mac: str
    name: str
    is_le_only: bool = False


def discover_printers(timeout_seconds: int = 6) -> list[BluetoothDevice]:
    """Scan nearby Bluetooth devices using bluetoothctl and return likely Nelko printers."""
    btctl = shutil.which("bluetoothctl")
    if not btctl:
        raise RuntimeError(
            "Bluetooth discovery requires 'bluetoothctl' (install with: sudo apt install bluez)."
        )

    # Trigger a short scan so powered-on printers appear in BlueZ cache
    subprocess.run(
        [btctl, "--timeout", str(timeout_seconds), "scan", "on"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )

    res = subprocess.run(
        [btctl, "devices"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )

    found: dict[str, BluetoothDevice] = {}
    for line in res.stdout.splitlines():
        # Format: "Device AA:BB:CC:DD:EE:FF PL70e-BT_XXXX"
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or parts[0] != "Device":
            continue
        mac, name = parts[1].upper(), parts[2].strip()
        if not MAC_RE.fullmatch(mac):
            continue
        upper_name = name.upper()
        if any(pat in upper_name for pat in NELKO_NAME_PATTERNS):
            is_le = upper_name.endswith("-LE") or upper_name.endswith("_LE")
            found[mac] = BluetoothDevice(mac=mac, name=name, is_le_only=is_le)

    # Sort Classic SPP devices ahead of BLE-only advertisements
    return sorted(found.values(), key=lambda d: (d.is_le_only, d.name, d.mac))


def detect_spp_channel(mac: str, default: int = 1) -> int:
    """Query SDP for Serial Port Profile RFCOMM channel, falling back to default."""
    sdptool = shutil.which("sdptool")
    if not sdptool:
        return default
    res = subprocess.run(
        [sdptool, "search", "--bdaddr", mac, "SP"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    match = re.search(r"Channel:\s*(\d+)", res.stdout)
    return int(match.group(1)) if match else default


def _require_af_bluetooth() -> None:
    if not hasattr(socket, "AF_BLUETOOTH"):
        raise RuntimeError(
            "This Python build does not have socket.AF_BLUETOOTH support. "
            "Use the system Python 3 on Linux."
        )


def probe_printer(mac: str, channel: int = 1, timeout: float = 8.0) -> bytes | None:
    """Open an RFCOMM connection, send a read-only TSPL model query (~!T), and close cleanly."""
    _require_af_bluetooth()
    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    sock.settimeout(timeout)
    try:
        sock.connect((mac, channel))
        sock.sendall(b"~!T\r\n")
        time.sleep(0.4)
        sock.settimeout(1.0)
        try:
            return sock.recv(256)
        except socket.timeout:
            return None
    finally:
        sock.close()


def send_payload(
    mac: str,
    payload: bytes,
    *,
    channel: int = 1,
    timeout: float = 15.0,
    chunk_size: int = 4096,
    chunk_delay: float = 0.02,
    drain_delay: float = 1.5,
) -> None:
    """Stream raw TSPL bytes to the printer over Bluetooth Classic RFCOMM."""
    _require_af_bluetooth()
    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    sock.settimeout(timeout)
    try:
        sock.connect((mac, channel))
        for offset in range(0, len(payload), chunk_size):
            sock.sendall(payload[offset : offset + chunk_size])
            time.sleep(chunk_delay)
        time.sleep(drain_delay)
    finally:
        sock.close()
