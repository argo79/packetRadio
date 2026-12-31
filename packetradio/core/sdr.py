"""SDR: avvio/stop di rtl_433 (decoder sensori ISM 433/868/915) e utilità.

Senza un dongle SDR collegato i comandi rispondono con un errore chiaro
("nessun device SDR"), ma l'integrazione resta pronta.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

LOG_DIR = Path("/tmp")
RTL433_LOG = LOG_DIR / "rtl_433.json"


def _which(name: str):
    e = shutil.which(name)
    if e:
        return e
    p = Path.home() / ".local" / "bin" / name
    return str(p) if p.is_file() else None


def rtl433_running() -> list[int]:
    try:
        out = subprocess.run(["pgrep", "-x", "rtl_433"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


def start_rtl433(freqs: str = "", log: Path | None = None) -> dict:
    exe = _which("rtl_433")
    if not exe:
        return {"ok": False, "detail": "rtl_433 non installato (apt install rtl-433)"}
    if rtl433_running():
        return {"ok": True, "detail": "rtl_433 già attivo"}
    cmd = [exe, "-F", "json"]
    for f in [x.strip() for x in (freqs or "").split(",") if x.strip()]:
        cmd += ["-f", f]
    log = log or RTL433_LOG
    try:
        fh = open(log, "ab")
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    time.sleep(1.0)
    if p.poll() is not None:
        tail = ""
        try:
            tail = log.read_text(errors="replace")[-200:]
        except OSError:
            pass
        return {"ok": False, "detail": "rtl_433 terminato (device SDR assente?): " + tail.strip()}
    return {"ok": True, "detail": f"rtl_433 avviato → {log}"}


def stop_rtl433(timeout: float = 3.0) -> int:
    pids = [p for p in rtl433_running() if p not in (os.getpid(), os.getppid())]
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.time() + timeout
    while time.time() < deadline and rtl433_running():
        time.sleep(0.2)
    for pid in rtl433_running():
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return len(pids)
