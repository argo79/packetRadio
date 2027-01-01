"""Raccolta stato live dei componenti del toolkit packet radio."""
from __future__ import annotations

import os
import shutil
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


def port_listening(port: int) -> bool:
    """True se la porta TCP e' in ascolto, SENZA aprire connessioni.

    Evita di collegarsi a AGWPE/KISS (Direwolf loggherebbe
    "Error getting message header ... Closing connection" a ogni check).
    """
    try:
        out = subprocess.run(["ss", "-ltnH"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        out = ""
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 4 and cols[3].rsplit(":", 1)[-1] == str(port):
            return True
    if not out:
        try:
            data = Path("/proc/net/tcp").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        for line in data.splitlines()[1:]:
            f = line.split()
            if len(f) > 3 and f[3] == "0A":  # 0A = LISTEN
                try:
                    if int(f[1].split(":")[1], 16) == int(port):
                        return True
                except (ValueError, IndexError):
                    pass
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
    from .gen import targets
    tg = targets()
    out = []
    for c in (tg["direwolf"], tg["direwolf2400"]):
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
    try:
        kport, aport = P.dw_ports(cfg)       # porte dell'istanza selezionata
    except Exception:  # noqa: BLE001
        kport, aport = P.KISS_PORT, P.AGWPE_PORT
    return {
        "running": bool(pids),
        "pids": pids,
        "agwpe": port_listening(aport),
        "kiss": port_listening(kport),
        "kiss_port": kport,
        "agwpe_port": aport,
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
        "http": port_listening(8080),
        "listener": _grep(log, ["Listening for incoming"]),
        "log": str(log),
    }


def ax25_status(cfg: dict) -> dict:
    addr = _run(["ip", "-br", "addr", "show", "ax0"]).strip()
    return {"iface": "ax0", "present": bool(addr), "addr": addr}


def rnsd_status(cfg: dict) -> dict:
    pids = P.running("rnsd")
    return {"running": bool(pids), "pids": pids}


def rns_status_text(cfg: dict, timeout: int = 8) -> str:
    """Output completo di ``rnstatus`` (stato Reticulum reale). Fallback: riepilogo rnsd."""
    exe = shutil.which("rnstatus") or str(Path.home() / ".local" / "bin" / "rnstatus")
    if exe and os.path.exists(exe):
        out = _run([exe], timeout=timeout).strip()
        if out:
            return out
    s = rnsd_status(cfg)
    return ("rnstatus non disponibile · rnsd "
            + ("ON" if s["running"] else "OFF") + f" pid={s.get('pids') or '-'}")


def yaac_status(cfg: dict) -> dict:
    pids = P.running("yaac")
    return {"running": bool(pids), "pids": pids}


def tncattach_status(cfg: dict) -> dict:
    addr = _run(["ip", "-br", "addr", "show", "tnc0"]).strip()
    return {"iface": "tnc0", "present": bool(addr), "addr": addr}


def collect(cfg: dict) -> dict:
    from . import config as C
    from . import gps as _gps
    try:
        from . import sdr as _sdr
    except Exception:  # noqa: BLE001
        _sdr = None
    return {
        "identity": C.call_with_ssid(cfg["identity"].get("callsign"), cfg["identity"].get("ssid")),
        "direwolf": direwolf_status(cfg),
        "pat": pat_status(cfg),
        "ax25": ax25_status(cfg),
        "rnsd": rnsd_status(cfg),
        "yaac": yaac_status(cfg),
        "gpsd": {"running": bool(_gps.gpsd_running().get("pids"))},
        "rtl433": {"running": bool(_sdr.rtl433_running()) if _sdr else False},
        "dump1090": {"running": bool(_sdr.dump1090_running()) if _sdr else False},
        "tncattach": tncattach_status(cfg),
    }
