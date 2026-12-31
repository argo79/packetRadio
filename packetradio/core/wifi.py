"""Scansione delle reti WiFi del sistema (per configurare il WiFi del RNode).

Usa ``nmcli`` (NetworkManager) e, come fallback, ``iw``/``iwlist``.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess


def wifi_scan(iface: str | None = None) -> list[dict]:
    """Ritorna ``[{"ssid": str, "security": str}]`` senza duplicati, ordinata per SSID."""
    nets = _nmcli() or _iw(iface) or _iwlist(iface)
    seen: dict[str, dict] = {}
    for n in nets:
        ssid = (n.get("ssid") or "").strip()
        if not ssid or ssid.startswith("\x00"):
            continue
        if ssid not in seen:
            seen[ssid] = {"ssid": ssid, "security": n.get("security") or "open"}
    return sorted(seen.values(), key=lambda x: x["ssid"].lower())


def _nmcli() -> list[dict]:
    if not shutil.which("nmcli"):
        return []
    try:
        out = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,SECURITY", "dev", "wifi", "list"],
            capture_output=True, text=True, timeout=15)
    except Exception:  # noqa: BLE001
        return []
    res: list[dict] = []
    for line in out.stdout.splitlines():
        if not line.strip():
            continue
        ssid, _, sec = line.partition(":")
        ssid = ssid.replace("\\:", ":").strip()
        sec = sec.strip()
        if ssid:
            res.append({"ssid": ssid, "security": sec or "open"})
    return res


def _iwlist(iface: str | None = None) -> list[dict]:
    if not shutil.which("iwlist"):
        return []
    dev = iface or _default_iface()
    if not dev:
        return []
    try:
        out = subprocess.run(["iwlist", dev, "scan"], capture_output=True, text=True, timeout=15)
    except Exception:  # noqa: BLE001
        return []
    res: list[dict] = []
    cur: dict | None = None
    for line in out.stdout.splitlines():
        m = re.search(r'ESSID:"(.*)"', line)
        if m:
            cur = {"ssid": m.group(1), "security": "open"}
            res.append(cur)
        elif cur is not None and ("WPA" in line or "RSN" in line):
            cur["security"] = "WPA"
    return res


def _iw(iface: str | None = None) -> list[dict]:
    if not shutil.which("iw"):
        return []
    dev = iface or _default_iface()
    if not dev:
        return []
    try:
        out = subprocess.run(["iw", "dev", dev, "scan"], capture_output=True, text=True, timeout=15)
    except Exception:  # noqa: BLE001
        return []
    res: list[dict] = []
    cur: dict | None = None
    for line in out.stdout.splitlines():
        m = re.search(r"SSID:\s*(.*)", line.strip())
        if m:
            cur = {"ssid": m.group(1).strip(), "security": "open"}
            res.append(cur)
        elif cur is not None and ("RSN:" in line or "WPA:" in line):
            cur["security"] = "WPA"
    return res


def _default_iface() -> str | None:
    try:
        for name in sorted(os.listdir("/sys/class/net")):
            if name.startswith("wl"):
                return name
    except OSError:
        pass
    return None
