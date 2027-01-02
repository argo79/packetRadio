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


def _track(tool: str, pid) -> None:
    """Registra il PID come NOSTRA istanza (per il pallino 'in uso')."""
    try:
        from . import process
        process.track(tool, pid)
    except Exception:  # noqa: BLE001
        pass


def rtl433_running() -> list[int]:
    try:
        out = subprocess.run(["pgrep", "-x", "rtl_433"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


SDR_APPS = ("gqrx", "rtl_433", "rtl_fm", "rtl_sdr", "rtl_power", "dump1090", "dump1090-mutability")


def sdr_user(exclude: str | None = None) -> str | None:
    """Ritorna il processo che sta usando l'SDR (un solo device alla volta), se presente."""
    for name in SDR_APPS:
        if name == exclude:
            continue
        try:
            out = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True,
                                 timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        if out.strip():
            return name
    return None


def _dump1090_which():
    return _which("dump1090") or _which("dump1090-mutability")


def dump1090_running() -> list[int]:
    """PIDs di dump1090 (pattern preciso: 'dump1090' come programma, non il comando stesso)."""
    try:
        out = subprocess.run(["pgrep", "-f", r"(^|/)dump1090(-mutability)?( |$)"],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    me = (os.getpid(), os.getppid())
    return [int(x) for x in out.split() if x.isdigit() and int(x) not in me]


def start_dump1090() -> dict:
    """Avvia dump1090 (ADS-B). Un solo processo può usare l'SDR."""
    exe = _dump1090_which()
    if not exe:
        return {"ok": False, "detail": "dump1090 non installato (apt install dump1090-mutability)"}
    if dump1090_running():
        return {"ok": True, "detail": "dump1090 già attivo"}
    busy = sdr_user(exclude="dump1090")
    if busy:
        return {"ok": False, "detail": f"SDR occupato da {busy}: chiudilo prima"}
    log = LOG_DIR / "dump1090.log"
    try:
        fh = open(log, "ab")
        p = subprocess.Popen([exe, "--net"], stdout=fh, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    time.sleep(1.0)
    if p.poll() is not None:
        return {"ok": False, "detail": "dump1090 terminato (device occupato?)"}
    _track("dump1090", p.pid)
    return {"ok": True, "detail": f"dump1090 avviato (web/30003) → {log}"}


def stop_dump1090(timeout: float = 3.0) -> int:
    pids = [p for p in dump1090_running() if p not in (os.getpid(), os.getppid())]
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.time() + timeout
    while time.time() < deadline and dump1090_running():
        time.sleep(0.2)
    for pid in dump1090_running():
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return len(pids)


ADSB_WEB_PORT = 8082
ADSB_LOCAL_WEB_PORT = 8083




_ADSB_MISSING = ("readsb non installato: esegui `bash setup_packet.sh` (installa readsb dal "
                 "repo wiedehopf) oppure `sudo bash -c \"$(wget -qO - "
                 "https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh)\"`")


def _adsb_exe():
    """Eseguibile del collettore ADS-B: readsb (preferito) o dump1090-fa."""
    return _which("readsb") or _which("dump1090-fa")


def adsb_collector_running() -> list[int]:
    """PID del collettore ADS-B locale (readsb)."""
    try:
        out = subprocess.run(["pgrep", "-x", "readsb"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


def start_adsb_client(cfg: dict) -> dict:
    """Avvia readsb locale che legge il feed ADS-B remoto scelto e serve il viewer web.

    Il feed è quello registrato (config `adsb.host` / `adsb.port` / `adsb.protocol`):
    ``readsb --net-only --net-connector host,porta,protocollo --net-web-port 8082``.
    Ritorna ``{ok, detail, url}`` con l'URL del visualizzatore aerei locale.
    """
    a = (cfg or {}).get("adsb") or {}
    host = a.get("host")
    if not host:
        return {"ok": False, "detail": "nessun feed ADS-B: SCAN RETE → ATTIVA → scegli 30003/30005"}
    exe = _adsb_exe()
    if not exe:
        return {"ok": False, "detail": _ADSB_MISSING}
    url = f"http://localhost:{ADSB_WEB_PORT}"
    if adsb_collector_running():
        return {"ok": True, "detail": f"collettore ADS-B già attivo → {url}", "url": url}
    port = int(a.get("port") or 30005)
    proto = a.get("protocol") or ("sbs" if port == 30003 else "beast")
    cmd = [exe, "--net-only", "--net-connector", f"{host},{port},{proto}",
           "--net-web-port", str(ADSB_WEB_PORT), "--write-json", "/tmp/readsb",
           "--net-api-port", "30106"]
    log = LOG_DIR / "readsb.log"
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
        return {"ok": False, "detail": "readsb terminato: " + tail.strip()}
    _track("readsb", p.pid)
    return {"ok": True, "detail": f"collettore ADS-B (feed {host}:{port} {proto}) → {url}",
            "url": url}


def start_adsb_local(cfg: dict) -> dict:
    """Avvia readsb sul dongle SDR locale (1090 MHz, ricezione aerei) + viewer web."""
    exe = _adsb_exe()
    if not exe:
        return {"ok": False, "detail": _ADSB_MISSING}
    url = f"http://localhost:{ADSB_LOCAL_WEB_PORT}"
    if adsb_collector_running():
        return {"ok": True, "detail": f"readsb già attivo → {url}", "url": url}
    busy = sdr_user(exclude="readsb")
    if busy:
        return {"ok": False, "detail": f"SDR occupato da {busy}: chiudilo prima"}
    cmd = [exe, "--device", "0", "--gain", "auto", "--net",
           "--net-web-port", str(ADSB_LOCAL_WEB_PORT), "--write-json", "/tmp/readsb",
           "--net-api-port", "30107"]
    log = LOG_DIR / "readsb-local.log"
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
        return {"ok": False, "detail": "readsb (locale) terminato: " + tail.strip()}
    _track("readsb", p.pid)
    return {"ok": True, "detail": f"readsb su 1090 MHz (dongle locale) → {url}", "url": url}


def start_rtl433(freqs: str = "", log: Path | None = None,
                 host: str | None = None, port=None) -> dict:
    exe = _which("rtl_433")
    if not exe:
        return {"ok": False, "detail": "rtl_433 non installato (apt install rtl-433)"}
    if rtl433_running():
        return {"ok": True, "detail": "rtl_433 già attivo"}
    busy = sdr_user(exclude="rtl_433")
    if busy:
        return {"ok": False, "detail": f"SDR occupato da {busy}: chiudilo prima"}
    cmd = [exe, "-F", "json"]
    if host:                     # SDR via IP (rtl_tcp remoto)
        cmd += ["-d", f"rtl_tcp:{host}:{int(port or 1234)}"]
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
    _track("rtl_433", p.pid)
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
