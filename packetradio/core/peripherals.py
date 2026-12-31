"""Riconoscimento robusto periferiche con dettagli (vendor/model/vid:pid/serial/by-id/busy)."""
from __future__ import annotations

import glob
import os
import re
import subprocess
from pathlib import Path

from . import hardware

KNOWN_VID = {
    "0d8c": "digirig",   # C-Media (Digirig audio + CM108 PTT)
    "001f": "audio",     # AB13X
    "1546": "gps",       # u-blox
    "303a": "rnode",     # Espressif (RNode)
    "0403": "rnode",     # FTDI
    "10c4": "rnode",     # CP210x
    "1a86": "rnode",     # CH340/CH9102
}


def _run(cmd, timeout: float = 3.0) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def usb_names() -> dict:
    """vid:pid -> 'Vendor Product' (da lsusb)."""
    out = {}
    for line in _run(["lsusb"]).splitlines():
        m = re.search(r"ID ([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s*(.*)$", line)
        if m:
            out[m.group(1).lower()] = m.group(2).strip()
    return out


def _names(pids) -> str:
    out = []
    for pid in pids[:3]:
        try:
            out.append(Path(f"/proc/{pid}/comm").read_text().strip())
        except OSError:
            pass
    return ", ".join(dict.fromkeys(out))


def busy_proc(dev: str) -> str:
    """Nome del processo che usa la porta (fuser/lsof), o ''."""
    for cmd in (["fuser", dev], ["lsof", "-t", dev]):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.SubprocessError):
            continue
        pids = re.findall(r"\d+", (p.stdout or "") + (p.stderr or ""))
        if pids:
            return _names(pids) or "?"
    return ""


def by_id(dev: str) -> str:
    for p in glob.glob("/dev/serial/by-id/*"):
        try:
            if os.path.realpath(p) == os.path.realpath(dev):
                return p
        except OSError:
            pass
    return ""


def _sysfs_serial(dev: str) -> str:
    try:
        b = Path(os.path.realpath(dev)).name
        d = Path(f"/sys/class/tty/{b}/device").resolve()
        for _ in range(6):
            f = d / "serial"
            if f.is_file():
                return f.read_text().strip()
            d = d.parent
    except OSError:
        pass
    return ""


def rnode_firmware(dev: str) -> str:
    """Legge il firmware RNode (solo se la porta non e' occupata)."""
    if busy_proc(dev):
        return ""
    try:
        from . import rnode
        r = rnode.info(dev)
        m = re.search(r"firmware version:\s*([0-9.]+)", r.get("detail", ""), re.I)
        if m:
            return m.group(1)
    except Exception:  # noqa: BLE001
        pass
    return ""


def tty_records() -> list:
    names = usb_names()
    vmap = hardware.usb_tty_map()
    recs = []
    for dev in sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")):
        vidpid = (vmap.get(dev) or "").lower()
        vid, _, pid = vidpid.partition(":")
        cls = KNOWN_VID.get(vid, "unknown") if vid else "unknown"
        rec = {
            "class": cls, "dev": dev, "by_id": by_id(dev),
            "vid": vid, "pid": pid, "vidpid": vidpid,
            "serial": _sysfs_serial(dev),
            "vendor_product": names.get(vidpid, ""),
            "busy": busy_proc(dev),
        }
        if cls == "rnode" and not rec["busy"]:
            rec["firmware"] = rnode_firmware(dev)
        if not rec["busy"]:
            try:
                from . import gps as _gps
                gd = _gps.gpsd_running().get("device", "")
                if gd and dev in gd:
                    rec["busy"] = "gpsd"
            except Exception:  # noqa: BLE001
                pass
        recs.append(rec)
    return recs


def gpsd_info() -> dict:
    from . import gps
    st = gps.gpsd_running()
    return {"active": bool(st["pids"]), "device": st["device"],
            "gps_tty": gps.gps_tty(), "devices": gps.gpsd_devices()}


def report() -> dict:
    from . import detect as det
    d = det.detect()
    return {
        "ttys": tty_records(),
        "audio": d["audio"],
        "cm108": d["cm108"],
        "adevice": d.get("adevice_suggested"),
        "gpsd": gpsd_info(),
        "udev_rules": d.get("udev_rules", []),
    }


def format_report(r: dict | None = None) -> str:
    r = r or report()
    lines = ["== PERIFERICHE =="]
    for t in r["ttys"]:
        head = (f"[{t['class'].upper()}] {t['dev']}  ({t['vidpid'] or '?'})  "
                f"{t['vendor_product'] or ''}").rstrip()
        lines.append(head)
        if t.get("by_id"):
            lines.append(f"    by-id : {t['by_id']}")
        if t.get("serial"):
            lines.append(f"    serial: {t['serial']}")
        lines.append(f"    busy  : {t['busy'] or '-'}")
        if t.get("firmware"):
            lines.append(f"    firmware: {t['firmware']}")
        if t["class"] == "gps":
            g = r.get("gpsd", {})
            devs = g.get("devices") or []
            attached = (t["dev"] in (g.get("device") or "")) or (t["dev"] in devs)
            extra = f"  devices={devs}" if devs else ""
            lines.append(f"    gpsd  : {'collegato' if attached else 'non collegato'}{extra}")
    lines.append("== AUDIO / DIGIRIG ==")
    lines.append(f"    ADEVICE suggerito: {r.get('adevice')}")
    for c in r.get("cm108", []):
        lines.append(f"    CM108: {c['hid']}  {c['plughw']}")
    return "\n".join(lines)
