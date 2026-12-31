"""Gestione dei processi del toolkit (start/stop/stato)."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .gen import repo_root

LOG_DIR = Path(os.environ.get("TMPDIR", "/tmp"))
DW_LOG = LOG_DIR / f"direwolf-{os.environ.get('USER', 'user')}.log"
RNS_PTY = "/tmp/kiss-direwolf"
KISS_PORT = 8001
AGWPE_PORT = 8000

# tool -> (pgrep pattern, full-match?)
PATTERNS = {
    "direwolf": ("direwolf", False),
    "pat": ("pat", False),
    # pattern preciso: "rnsd" come programma (inizio riga o dopo /), NON una
    # qualunque occorrenza (altrimenti `packetradio stop rnsd` matcha se stesso)
    "rnsd": (r"(^|/)rnsd( |$)", True),
    "yaac": ("YAAC", True),
    "socat": ("kiss-direwolf", True),
}

TOOL_KEYS = ["direwolf", "pat", "rnsd", "yaac"]
TOOL_LABELS = {
    "direwolf": "Direwolf (TNC / AGWPE+KISS)",
    "pat": "Pat (Winlink web UI)",
    "rnsd": "Reticulum (rnsd)",
    "yaac": "YAAC (APRS client)",
}


def _which(name: str):
    exe = shutil.which(name)
    if exe:
        return exe
    local = Path.home() / ".local" / "bin" / name
    if local.is_file() and os.access(local, os.X_OK):
        return str(local)
    return None


def pgrep(pattern: str, full: bool = False) -> list[int]:
    cmd = ["pgrep", "-f", pattern] if full else ["pgrep", "-x", pattern]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


def running(tool: str) -> list[int]:
    if tool not in PATTERNS:
        return []
    pat, full = PATTERNS[tool]
    return pgrep(pat, full)


def is_running(tool: str) -> bool:
    return bool(running(tool))


def _spawn(cmd, log: Path | None = None, env: dict | None = None):
    env2 = os.environ.copy()
    env2.update(env or {})
    kwargs = dict(stdin=subprocess.DEVNULL, start_new_session=True, env=env2)
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        f = open(log, "ab")
        return subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, **kwargs)
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)


def start_socat() -> bool:
    """Bridge KISS TCP <-> PTY per Reticulum (come start_packet.sh)."""
    if is_running("socat"):
        return False
    exe = _which("socat")
    if not exe:
        return False
    _spawn([exe, f"pty,raw,echo=0,link={RNS_PTY}", f"tcp:127.0.0.1:{KISS_PORT}"],
           log=LOG_DIR / "kiss-direwolf-socat.log")
    return True


def start_direwolf(cfg: dict, mode: str | None = None) -> str:
    if is_running("direwolf"):
        return "già attivo"
    exe = _which("direwolf")
    if not exe:
        raise RuntimeError("direwolf non installato (esegui setup_packet.sh)")
    if mode is None:
        mode = "aprs" if cfg["aprs"].get("enabled") else "2400"
    from .gen import targets
    t = targets()
    conf = t["direwolf"] if mode == "aprs" else t["direwolf2400"]
    if not Path(conf).is_file():
        raise RuntimeError(f"config Direwolf mancante: {conf} (avvia packetradio-tui/gui o 'packetradio sync')")
    _spawn([exe, "-c", str(conf)], log=DW_LOG)
    start_socat()
    return f"avviato ({mode})"


def start_pat(cfg: dict | None = None) -> str:
    if is_running("pat"):
        return "già attivo"
    exe = _which("pat")
    if not exe:
        raise RuntimeError("pat non installato (esegui setup_packet.sh)")
    # GZIP_EXPERIMENT=0: evita "Bad checksum" del gzip sperimentale
    _spawn([exe, "http"], env={"GZIP_EXPERIMENT": "0"}, log=LOG_DIR / "pat-http.log")
    return "avviato (http://localhost:8080)"


def start_rnsd(cfg: dict | None = None) -> str:
    if is_running("rnsd"):
        return "già attivo"
    exe = _which("rnsd")
    if not exe:
        raise RuntimeError("rnsd non trovato (pipx install rns)")
    _spawn([exe], log=LOG_DIR / "rnsd.log")
    return "avviato"


def start_yaac(cfg: dict | None = None) -> str:
    if is_running("yaac"):
        return "già attivo"
    exe = _which("yaac")
    if not exe:
        raise RuntimeError("yaac non trovato (esegui setup_packet.sh)")
    _spawn([exe], log=LOG_DIR / "yaac.log")
    return "avviato"


STARTERS = {
    "direwolf": start_direwolf,
    "pat": start_pat,
    "rnsd": start_rnsd,
    "yaac": start_yaac,
}


def start(tool: str, cfg: dict) -> str:
    if tool not in STARTERS:
        raise RuntimeError(f"tool sconosciuto: {tool}")
    res = STARTERS[tool](cfg)
    try:
        from . import events
        events.publish("component.started", {"tool": tool, "result": res})
    except Exception:  # noqa: BLE001
        pass
    return res


def stop(tool: str, timeout: float = 4.0) -> int:
    me = {os.getpid(), os.getppid()}
    pids = [p for p in running(tool) if p not in me]
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.time() + timeout
    while time.time() < deadline and [p for p in running(tool) if p not in me]:
        time.sleep(0.2)
    for pid in [p for p in running(tool) if p not in me]:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if tool == "direwolf":
        stop("socat", timeout=1.0)
    try:
        from . import events
        events.publish("component.stopped", {"tool": tool, "pids": len(pids)})
    except Exception:  # noqa: BLE001
        pass
    return len(pids)
