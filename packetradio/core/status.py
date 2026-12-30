"""Raccolta stato live dei componenti del toolkit packet radio."""
from __future__ import annotations

import socket
import subprocess
from pathlib import Path

from . import process as P
from .gen import repo_root


def _run(cmd, timeout=3):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def port_open(host: str, port, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _grep(path: Path, needles: list[str]) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in reversed(text.splitlines()):
        low = line.lower()
        if any(n.lower() in low for n in needles):
            return line.strip()
    return ""


def _modem_lines() -> list[str]:
    out = []
    for c in (Path.home() / "direwolf.conf",
              repo_root() / "configs" / "direwolf-packet-2400.conf"):
        try:
            for line in c.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if s.upper().startswith("MODEM"):
                    out.append(s)
        except OSError:
            pass
    return out


def direwolf_status(cfg: dict) -> dict:
    pids = P.running("direwolf")
    return {
        "running": bool(pids),
        "pids": pids,
        "agwpe": port_open("127.0.0.1", P.AGWPE_PORT),
        "kiss": port_open("127.0.0.1", P.KISS_PORT),
        "aprs_is": _grep(P.DW_LOG, ["IGate", "APRS-IS", "login"]),
        "audio": _grep(P.DW_LOG, ["audio level"]),
        "modem": _modem_lines(),
        "log": str(P.DW_LOG),
    }


def pat_status(cfg: dict) -> dict:
    pids = P.running("pat")
    log = Path.home() / ".local" / "state" / "pat" / "pat.log"
    return {
        "running": bool(pids),
        "pids": pids,
        "http": port_open("127.0.0.1", 8080),
        "listener": _grep(log, ["Listening for incoming"]),
        "log": str(log),
    }


def ax25_status(cfg: dict) -> dict:
    addr = _run(["ip", "-br", "addr", "show", "ax0"]).strip()
    return {"iface": "ax0", "present": bool(addr), "addr": addr}


def rnsd_status(cfg: dict) -> dict:
    pids = P.running("rnsd")
    return {"running": bool(pids), "pids": pids}


def yaac_status(cfg: dict) -> dict:
    pids = P.running("yaac")
    return {"running": bool(pids), "pids": pids}


def collect(cfg: dict) -> dict:
    from . import config as C

    return {
        "identity": C.call_with_ssid(cfg["identity"].get("callsign"), cfg["identity"].get("ssid")),
        "direwolf": direwolf_status(cfg),
        "pat": pat_status(cfg),
        "ax25": ax25_status(cfg),
        "rnsd": rnsd_status(cfg),
        "yaac": yaac_status(cfg),
    }
