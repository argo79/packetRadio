"""Rilevamento periferiche: schede audio, CM108 (PTT), seriali, RNode, USB."""
from __future__ import annotations

import glob
import re
import shutil
import subprocess


def _run(cmd, timeout: float = 5.0) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return ""


# Nomi leggibili dei device USB radio (VID:PID -> nome breve)
USB_NAMES = {
    "303a:1001": "Heltec",      # Espressif USB-JTAG/serial (Heltec V3 / RNode)
    "303a:0002": "Heltec",
    "10c4:ea60": "CP210x",      # RNode via CP210x
    "0403:6001": "FTDI",        # RNode via FTDI
    "1a86:7523": "CH340",       # RNode via CH340
    "1546:01a7": "u-blox 7",
    "1546:01a8": "u-blox 8",
    "1546:01a9": "u-blox 9",
}


def usb_device_name(vidpid: str | None) -> str:
    """Nome leggibile del device radio da VID:PID (es. ``303a:1001`` -> ``Heltec``)."""
    return USB_NAMES.get(str(vidpid or "").lower(), "")


def audio_cards() -> list[dict]:
    """Schede audio da `aplay -l` (IT/EN). Es. plughw:2,0."""
    out = _run(["aplay", "-l"])
    res = []
    pat = re.compile(r"(?:card|scheda)\s+(\d+):\s+[^[]*\[([^\]]*)\],\s+"
                     r"(?:device|dispositivo)\s+(\d+):\s+(.*)")
    for line in out.splitlines():
        m = pat.search(line)
        if m:
            card, name, dev, desc = m.groups()
            res.append({
                "card": int(card), "device": int(dev), "name": name.strip(),
                "desc": desc.strip(), "plughw": f"plughw:{card},{dev}",
            })
    return res


def cm108_devices() -> list[dict]:
    """Dispositivi CM108 con GPIO PTT da `cm108` (senza argomenti)."""
    out = _run(["cm108"])
    res, seen = [], set()
    for line in out.splitlines():
        if not line.startswith("**"):
            continue
        hid = re.search(r"(/dev/hidraw\d+)", line)
        plug = re.search(r"(plughw:\d+,\d+)", line)
        key = (hid.group(1) if hid else "", plug.group(1) if plug else "")
        if not key[0] or key in seen:
            continue
        seen.add(key)
        res.append({"hid": key[0], "plughw": key[1], "raw": line.strip()})
    return res


def serial_ports() -> list[str]:
    return sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))


def rnode_info(port: str) -> str:
    if not shutil.which("rnodeconf"):
        return "rnodeconf non installato"
    return _run(["rnodeconf", "-i", port], timeout=8).strip()


def usb_relevant() -> list[str]:
    """Righe di `lsusb` pertinenti a interfacce radio/TNC."""
    out = _run(["lsusb"])
    keys = ("C-Media", "RNode", "Heltec", "CH340", "CP210", "FTDI",
            "Silicon Labs", "Digirig", "Prolific")
    return [l.strip() for l in out.splitlines() if any(k.lower() in l.lower() for k in keys)]


def in_audio_group():
    import grp
    import os
    try:
        gid = grp.getgrnam("audio").gr_gid
    except KeyError:
        return None
    return os.getgid() == gid or gid in os.getgroups()


def have() -> dict:
    return {t: bool(shutil.which(t)) for t in
            ("direwolf", "pat", "rnsd", "yaac", "socat", "cm108", "rigctl",
             "rnodeconf", "aplay", "kissattach")}


def usb_tty_map() -> dict:
    """Mappa /dev/ttyUSB*|ttyACM* -> 'vid:pid' (via udevadm), '' se sconosciuto."""
    res: dict = {}
    for path in sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")):
        vid = pid = ""
        try:
            out = subprocess.run(["udevadm", "info", "-q", "property", "-n", path],
                                 capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                if line.startswith("ID_VENDOR_ID="):
                    vid = line.split("=", 1)[1].strip().lower()
                elif line.startswith("ID_MODEL_ID="):
                    pid = line.split("=", 1)[1].strip().lower()
        except (OSError, subprocess.SubprocessError):
            pass
        res[path] = f"{vid}:{pid}" if (vid and pid) else ""
    return res


def detect_all() -> dict:
    return {
        "audio": audio_cards(),
        "cm108": cm108_devices(),
        "serial": serial_ports(),
        "usb": usb_relevant(),
        "audio_group": in_audio_group(),
        "tools": have(),
    }
