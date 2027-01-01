"""Applicativi esterni (Reticulum & co.): registro + avvio in terminale separato."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

APPS = [
    {"key": "nomadnet", "name": "NomadNet", "cmd": ["nomadnet"], "term": True,
     "desc": "Nomad Network — messaggi/pagine su Reticulum"},
    {"key": "rnx", "name": "rnx", "cmd": ["rnx"], "term": True,
     "desc": "Reticulum remote execution (destinazione + comando)"},
    {"key": "rnsh", "name": "rnsh", "cmd": ["rnsh"], "term": True,
     "desc": "Reticulum remote shell (destinazione)"},
    {"key": "rncp", "name": "rncp", "cmd": ["rncp"], "term": True,
     "desc": "Reticulum file transfer (file + destinazione)"},
    {"key": "fldigi", "name": "fldigi", "cmd": ["fldigi"], "term": False,
     "desc": "modi digitali soundcard (PSK/RTTY/Olivia/CW...)"},
    {"key": "flmsg", "name": "flmsg", "cmd": ["flmsg"], "term": False,
     "desc": "NBEMS: moduli emergenza (ICS-213)"},
    {"key": "js8call", "name": "JS8Call", "cmd": ["js8call"], "term": False,
     "desc": "messaggi HF weak-signal"},
    {"key": "wsjtx", "name": "WSJT-X", "cmd": ["wsjtx"], "term": False,
     "desc": "FT8/FT4"},
    {"key": "freedv", "name": "FreeDV", "cmd": ["freedv"], "term": False,
     "desc": "voce digitale"},
    {"key": "qsstv", "name": "QSSTV", "cmd": ["qsstv"], "term": False,
     "desc": "SSTV immagini via radio"},
    {"key": "gqrx", "name": "GQRX", "cmd": ["gqrx"], "term": False,
     "desc": "ricevitore SDR"},
]
APP_BY_KEY = {a["key"]: a for a in APPS}


def _exe(name: str):
    e = shutil.which(name)
    if e:
        return e
    p = Path.home() / ".local" / "bin" / name
    return str(p) if p.is_file() and os.access(p, os.X_OK) else None


def terminal_cmd(cmd: list[str]):
    for emu in (["x-terminal-emulator", "-e"], ["gnome-terminal", "--"],
                ["konsole", "-e"], ["xterm", "-e"]):
        if shutil.which(emu[0]):
            return emu + cmd
    return None


def open_term(cmd: list[str]) -> dict:
    """Apre ``cmd`` in una finestra di terminale separata (per app TUI/full-screen)."""
    t = terminal_cmd(cmd)
    if not t:
        return {"ok": False, "detail": "nessun emulatore di terminale; esegui a mano: " + " ".join(cmd)}
    try:
        subprocess.Popen(t, start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "detail": "avviato in terminale: " + " ".join(cmd)}


def launch(key: str, args: list[str] | None = None) -> dict:
    a = APP_BY_KEY.get(key)
    if not a:
        return {"ok": False, "detail": f"app sconosciuta: {key}"}
    exe = _exe(a["cmd"][0])
    if not exe:
        return {"ok": False, "detail": f"{a['name']} non installato ({a['cmd'][0]})"}
    cmd = [exe] + list(args or [])
    if a.get("term"):
        return open_term(cmd)
    try:
        p = subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    try:
        from . import process
        process.track(key, p.pid)      # nostra istanza (per il pallino "in uso")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "detail": "avviato: " + a["name"]}
