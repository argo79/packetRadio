"""Gestione GPS (u-blox) via gpsd + client cgps (terminale) / xgps (GUI)."""
from __future__ import annotations

import json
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


def gpsd_devices(timeout: float = 2.0) -> list:
    """Device gestiti da gpsd (via ?DEVICES;). gpsd manda prima VERSION poi DEVICES."""
    data = b""
    try:
        with socket.create_connection(("127.0.0.1", 2947), timeout=timeout) as s:
            s.settimeout(0.8)
            s.sendall(b"?DEVICES;\n")
            for _ in range(10):
                try:
                    chunk = s.recv(4096)
                except socket.timeout:
                    break
                if not chunk:
                    break
                data += chunk
                if b'"DEVICES"' in data:
                    break
    except OSError:
        return []
    for line in data.split(b"\n"):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line.decode("utf-8", "replace"))
        except (ValueError, UnicodeDecodeError):
            continue
        if obj.get("class") == "DEVICES":
            return [d.get("path") for d in obj.get("devices", []) if d.get("path")]
    return []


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
    r = _sudo([exe, "-n", tty])
    if r.get("ok"):
        try:
            from . import process
            for pid in gpsd_running().get("pids", []):
                process.track("gpsd", pid)     # nostra istanza
        except Exception:  # noqa: BLE001
            pass
    return r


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
    """Sistema /etc/default/gpsd (DEVICES="") + restart gpsd + aggancia il GPS (gpsdctl add)."""
    tty = gps_tty()
    if not tty:
        return {"ok": False, "detail": "GPS u-blox non trovato (VID 1546)"}
    cmd = (
        "sed -i 's|^DEVICES=.*|DEVICES=\"\"|' /etc/default/gpsd; "
        "systemctl restart gpsd; sleep 1; "
        f"GPSD_SOCKET=/run/gpsd.sock /usr/sbin/gpsdctl add {tty} || true; "
        "udevadm trigger --action=add --subsystem-match=tty || true"
    )
    r = _sudo(["sh", "-c", cmd], timeout=30)
    devs = gpsd_devices()
    if tty in devs:
        return {"ok": True, "detail": f"gpsd su {tty} (DEVICES=\"\" + USBAUTO)"}
    return {"ok": False,
            "detail": (r["detail"] + f" | devices={devs}").strip()}


def _terminal_cmd(cmd: list[str]):
    for emu in (["x-terminal-emulator", "-e"], ["gnome-terminal", "--"],
                ["konsole", "-e"], ["xterm", "-e"]):
        if shutil.which(emu[0]):
            return emu + cmd
    return None


def open_cgps_term() -> dict:
    """Apre cgps in una FINESTRA di terminale separata (non dentro la GUI/TUI)."""
    if not shutil.which("cgps"):
        return {"ok": False, "detail": "cgps non installato (apt install gpsd-clients)"}
    t = _terminal_cmd(["cgps"])
    if not t:
        return {"ok": False, "detail": "nessun emulatore di terminale; esegui 'cgps' a mano"}
    try:
        subprocess.Popen(t, start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "detail": "cgps in finestra terminale"}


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
