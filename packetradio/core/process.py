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


# --- tracciamento delle NOSTRE istanze (PID file in STATE_DIR/pids/<tool>.pid) ---
def _pid_file(tool: str) -> Path:
    from .config import STATE_DIR
    d = Path(STATE_DIR) / "pids"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d / f"{tool}.pid"


def _alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True        # processo di un altro utente (es. gpsd via sudo): vivo
    except OSError:
        return False
    return True


def _read_ours(tool: str) -> list[int]:
    try:
        return [int(x) for x in _pid_file(tool).read_text().split() if x.isdigit()]
    except (OSError, ValueError):
        return []


def _write_ours(tool: str, pids) -> None:
    try:
        _pid_file(tool).write_text(" ".join(str(p) for p in sorted(set(pids))) + "\n")
    except OSError:
        pass


def track(tool: str, pid) -> None:
    """Registra un PID avviato da NOI (per distinguere le nostre istanze)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return
    keep = [p for p in _read_ours(tool) if _alive(p)]
    if pid not in keep:
        keep.append(pid)
    _write_ours(tool, keep)


def our_running(tool: str) -> list[int]:
    """PID delle NOSTRE istanze ancora vive del tool (non quelle avviate da altri)."""
    pids = _read_ours(tool)
    alive = [p for p in pids if _alive(p)]
    if alive != pids:
        _write_ours(tool, alive)
    return alive


def our_is_running(tool: str) -> bool:
    return bool(our_running(tool))


def _spawn(cmd, log: Path | None = None, env: dict | None = None,
           tool: str | None = None):
    env2 = os.environ.copy()
    env2.update(env or {})
    kwargs = dict(stdin=subprocess.DEVNULL, start_new_session=True, env=env2)
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        f = open(log, "ab")
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, **kwargs)
    else:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
    if tool:
        track(tool, p.pid)
    return p


def start_socat(port: int = KISS_PORT) -> bool:
    """Bridge KISS TCP <-> PTY per Reticulum (come start_packet.sh)."""
    if is_running("socat"):
        return False
    exe = _which("socat")
    if not exe:
        return False
    _spawn([exe, f"pty,raw,echo=0,link={RNS_PTY}", f"tcp:127.0.0.1:{int(port)}"],
           log=LOG_DIR / "kiss-direwolf-socat.log", tool="socat")
    return True


def dw_instance(cfg: dict) -> int:
    """Istanza Direwolf selezionata = indice dell'interfaccia audio scelta (`iface_sel.audio`).

    Nessun costo quando l'istanza e' 0 (default): evita `enumerate_ifaces` (aplay/lsusb).
    """
    try:
        from . import availability as _av
        i = _av.selected(cfg, "audio")
        if i <= 0:
            return 0
        lst = _av.enumerate_ifaces(cfg).get("audio") or []
        if lst and not (0 <= i < len(lst)):
            return 0
        return int(i)
    except Exception:  # noqa: BLE001
        return 0


def dw_ports(cfg: dict) -> tuple[int, int]:
    """(porta KISS, porta AGWPE) dell'istanza Direwolf selezionata (8001+2N / 8000+2N)."""
    inst = dw_instance(cfg)
    return KISS_PORT + inst * 2, AGWPE_PORT + inst * 2


def kiss_port(cfg: dict) -> int:
    """Porta KISS per tncattach/ax25/Reticulum: quella dell'istanza Direwolf selezionata.

    Resta il valore del profilo (`packet_ip.kiss_port`) se il KISS e' **seriale** o
    **remoto** (host diverso da localhost): in quel caso non e' un'istanza locale.
    """
    p = (cfg or {}).get("packet_ip") or {}
    host = str(p.get("kiss_host") or "127.0.0.1").strip().lower()
    if str(p.get("kiss_mode") or "tcp") == "serial" or host not in ("", "127.0.0.1", "localhost"):
        try:
            return int(p.get("kiss_port") or KISS_PORT)
        except (TypeError, ValueError):
            return KISS_PORT
    return dw_ports(cfg)[0]


def _instance_conf(conf_path, instance: int, audio: str | None = None):
    """Crea una config Direwolf per l'istanza N con KISS/AGWPE offset e ADEVICE scelto."""
    import re
    kp = KISS_PORT + instance * 2
    ap = AGWPE_PORT + instance * 2
    txt = Path(conf_path).read_text(encoding="utf-8", errors="replace")
    txt = re.sub(r"(?m)^KISSPORT\s+\d+", f"KISSPORT  {kp}", txt)
    txt = re.sub(r"(?m)^AGWPORT\s+\d+", f"AGWPORT  {ap}", txt)
    if audio:
        txt = re.sub(r"(?m)^ADEVICE\s+\S+", f"ADEVICE  {audio}", txt)
    out = Path(conf_path).with_name(f"direwolf-inst{instance}.conf")
    out.write_text(txt, encoding="utf-8")
    return str(out), kp, ap


def start_direwolf(cfg: dict, mode: str | None = None, instance: int | None = None,
                   audio: str | None = None) -> str:
    exe = _which("direwolf")
    if not exe:
        raise RuntimeError("direwolf non installato (esegui setup_packet.sh)")
    if instance is None:
        instance = dw_instance(cfg)          # istanza = interfaccia audio selezionata
    if mode is None:
        mode = "aprs" if cfg["aprs"].get("enabled") else "2400"
    if audio is None:
        try:
            from . import availability as _av
            sel = _av.selected_dev(cfg, "audio")
            if sel and sel != cfg.get("audio", {}).get("device"):
                audio = sel
        except Exception:  # noqa: BLE001
            pass
    from .gen import targets
    t = targets()
    conf = {"aprs": t["direwolf"], "2400": t["direwolf2400"],
            "tnc2400": t["direwolf2400"],          # TNC 2400 = packet 2400 puro KISS
            "tnc1200": t["direwolf1200"]}.get(mode, t["direwolf"])
    if not Path(conf).is_file():
        raise RuntimeError(f"config Direwolf mancante: {conf} (avvia packetradio-tui/gui o 'packetradio sync')")
    if instance:
        conf, kp, ap = _instance_conf(conf, instance, audio)
    else:
        if audio:
            conf, kp, ap = _instance_conf(conf, instance, audio)
        else:
            kp, ap = KISS_PORT, AGWPE_PORT
    _spawn([exe, "-c", str(conf)], log=DW_LOG, tool="direwolf")
    start_socat() if instance == 0 else None
    extra = f" istanza={instance} KISS={kp} AGWPE={ap}" if instance or audio else ""
    return f"avviato ({mode}){extra}"


def tncattach_running() -> list[int]:
    try:
        out = subprocess.run(["pgrep", "-x", "tncattach"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


def start_tncattach(cfg: dict) -> str:
    """IP over packet via tncattach (KISS 8001) — senza callsign/SSID."""
    if tncattach_running():
        return "già attivo"
    exe = _which("tncattach")
    if not exe:
        raise RuntimeError("tncattach non installato (esegui setup_packet.sh)")
    p = cfg.get("packet_ip", {})
    ip = p.get("ip") or "10.92.0.10"
    subnet = str(p.get("subnet") or "")
    prefix = 24
    if "/" in subnet:
        try:
            prefix = int(subnet.split("/")[1])
        except (ValueError, IndexError):
            prefix = 24
    cidr = f"{ip}/{prefix}"
    kport = kiss_port(cfg)          # porta KISS dell'istanza Direwolf selezionata
    r = subprocess.run(["sudo", "-n", exe, "-T", "-H", "127.0.0.1", "-P", str(kport),
                        "--ipv4", cidr, "--mtu", "500", "-v"],
                       capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError("tncattach fallito (serve sudo?): "
                           + (r.stderr or r.stdout).strip()[:120])
    return f"tncattach avviato: tnc0 {cidr}"


def stop_tncattach() -> int:
    pids = tncattach_running()
    for pid in pids:
        try:
            subprocess.run(["sudo", "-n", "kill", str(pid)], capture_output=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass
    return len(pids)


def start_pat(cfg: dict | None = None) -> str:
    if is_running("pat"):
        return "già attivo"
    exe = _which("pat")
    if not exe:
        raise RuntimeError("pat non installato (esegui setup_packet.sh)")
    # GZIP_EXPERIMENT=0: evita "Bad checksum" del gzip sperimentale
    _spawn([exe, "http"], env={"GZIP_EXPERIMENT": "0"}, log=LOG_DIR / "pat-http.log",
           tool="pat")
    return "avviato (http://localhost:8080)"


def start_rnsd(cfg: dict | None = None) -> str:
    if is_running("rnsd"):
        return "già attivo"
    exe = _which("rnsd")
    if not exe:
        raise RuntimeError("rnsd non trovato (pipx install rns)")
    _spawn([exe], log=LOG_DIR / "rnsd.log", tool="rnsd")
    return "avviato"


def start_yaac(cfg: dict | None = None) -> str:
    if is_running("yaac"):
        return "già attivo"
    exe = _which("yaac")
    if not exe:
        raise RuntimeError("yaac non trovato (esegui setup_packet.sh)")
    _spawn([exe], log=LOG_DIR / "yaac.log", tool="yaac")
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
