"""Rilevamento completo per nuovi utenti: audio, Digirig, udev, hidraw, ADEVICE."""
from __future__ import annotations

import glob
import os
import subprocess

from . import hardware


def _run(cmd, timeout: float = 4.0) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def detect() -> dict:
    cards = hardware.audio_cards()
    cm = hardware.cm108_devices()
    usb = _run(["lsusb"])
    digirig = [l.strip() for l in usb.splitlines() if "0d8c" in l.lower()]
    udev_paths = (
        "/etc/udev/rules.d/99-direwolf-cmedia.rules",
        "/usr/lib/udev/rules.d/99-direwolf-cmedia.rules",
        "/etc/udev/rules.d/99-digirig-lite.rules",
    )
    udev = [p for p in udev_paths if os.path.isfile(p)]
    hidraw = []
    for h in sorted(glob.glob("/dev/hidraw*")):
        try:
            st = os.stat(h)
            hidraw.append({"dev": h, "mode": oct(st.st_mode & 0o777)})
        except OSError:
            pass
    adev = None
    withp = [c for c in cm if c.get("plughw")]
    if withp:
        adev = withp[0]["plughw"]
    else:
        usb_cards = [c for c in cards
                     if "usb" in (c.get("name", "") + c.get("desc", "")).lower()]
        if usb_cards:
            adev = usb_cards[0]["plughw"]
    tty_map = hardware.usb_tty_map()
    rnodes = []
    gps = []
    for tty, vidpid in tty_map.items():
        if vidpid.startswith("1546:"):
            gps.append(tty)
        elif vidpid.startswith(("303a:", "0403:", "10c4:", "1a86:")):
            rnodes.append(tty)
    return {
        "audio": cards,
        "cm108": cm,
        "digirig_usb": digirig,
        "udev_rules": udev,
        "hidraw": hidraw,
        "audio_group": hardware.in_audio_group(),
        "adevice_suggested": adev,
        "tty_map": tty_map,
        "rnode": rnodes,
        "gps": gps,
    }
