"""Gestione GPS (u-blox) via gpsd + client cgps (terminale) / xgps (GUI)."""
from __future__ import annotations

import shutil
import socket
import subprocess

from . import hardware


def _exe(name: str):
    return shutil.which(name)


def gps_tty() -> str | None:
    """Tty del GPS u-blox (VID 1546)."""
    for tty, vidpid in hardware.usb_tty_map().items():
        if vidpid.startswith("1546:"):
            return tty
    return None


def gpsd_running() -> dict:
    pids = []
    try:
        out = subprocess.run(["pgrep", "-x", "gpsd"], capture_output=True, text=True).stdout
        pids = [int(x) for x in out.split() if x.isdigit()]
    except (OSError, subprocess.SubprocessError):
        pass
    dev = ""
    if pids:
        try:
            with open(f"/proc/{pids[0]}/cmdline", "r", errors="replace") as f:
                dev = f.read().replace("\x00", " ").strip()
        except OSError:
            pass
    return {"pids": pids, "device": dev}


def gpsd_port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 2947), timeout=0.5):
            return True
    except OSError:
        return False


def _sudo(cmd: list[str], timeout: int = 12) -> dict:
    try:
        p = subprocess.run(["sudo", "-n", *cmd], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return {"ok": False, "detail": str(e)}
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    ok = p.returncode == 0
    if not ok and "password" in out.lower():
        out = (out + " | serve sudo senza password (sudoers) o esegui a mano").strip()
    return {"ok": ok, "detail": out or f"rc={p.returncode}"}


def start(tty: str | None = None) -> dict:
    tty = tty or gps_tty()
    st = gpsd_running()
    if st["pids"]:
        if tty and tty not in st["device"]:
            return {"ok": False,
                    "detail": f"gpsd attivo su '{st['device']}' ma il GPS e' {tty}: "
                              "esegui 'packetradio gps restart'"}
        return {"ok": True, "detail": f"gpsd gia' attivo: {st['device']}"}
    if not tty:
        return {"ok": False, "detail": "GPS u-blox non trovato (VID 1546)"}
    exe = _exe("gpsd") or "/usr/sbin/gpsd"
    return _sudo([exe, "-n", tty])


def stop() -> dict:
    if not gpsd_running()["pids"]:
        return {"ok": True, "detail": "gpsd non attivo"}
    return _sudo(["pkill", "-x", "gpsd"])


def restart(tty: str | None = None) -> dict:
    r = stop()
    if not r["ok"]:
        return r
    return start(tty)


def fix() -> dict:
    """Sistema /etc/default/gpsd: DEVICES="" (USBAUTO gestisce solo i GPS 1546) + restart gpsd."""
    tty = gps_tty() or "?"
    cmd = "sed -i 's|^DEVICES=.*|DEVICES=\"\"|' /etc/default/gpsd && systemctl restart gpsd"
    r = _sudo(["sh", "-c", cmd], timeout=30)
    if r["ok"]:
        return {"ok": True, "detail": "DEVICES=\"\" in /etc/default/gpsd + gpsd riavviato"}
    return {"ok": False,
            "detail": f"manuale:  sudo {cmd}    (GPS u-blox atteso su {tty})"}


def open_cgps() -> dict:
    exe = _exe("cgps")
    if not exe:
        return {"ok": False, "detail": "cgps non installato (apt install gpsd-clients)"}
    try:
        subprocess.Popen([exe], start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "detail": "cgps avviato (terminale)"}


def open_xgps() -> dict:
    exe = _exe("xgps")
    if not exe:
        return {"ok": False, "detail": "xgps non installato (apt install gpsd-clients)"}
    try:
        subprocess.Popen([exe], start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "detail": "xgps avviato"}
