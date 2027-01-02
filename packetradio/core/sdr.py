"""SDR: avvio/stop di rtl_433 (decoder sensori ISM 433/868/915) e utilità.

Senza un dongle SDR collegato i comandi rispondono con un errore chiaro
("nessun device SDR"), ma l'integrazione resta pronta.
"""
from __future__ import annotations

import os
import shlex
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


TAR1090_URL = "http://localhost/tar1090"     # viewer web (tar1090) del servizio readsb locale
# `--net-connector` di readsb: `_in` = RICEVI dal feed remoto, `_out` = invii a lui.
ADSB_PROTO = {30003: "sbs_in", 30005: "beast_in"}


def _adsb_proto(port: int, proto: str | None = None) -> str:
    """Protocollo per `--net-connector` di readsb (ricezione: beast_in / sbs_in)."""
    if int(port) in ADSB_PROTO:
        return ADSB_PROTO[int(port)]
    p = str(proto or "beast").lower()
    return {"beast": "beast_in", "sbs": "sbs_in", "raw": "raw_in"}.get(p, "beast_in")


def adsb_remote_viewer_url(cfg: dict) -> str | None:
    """Viewer tar1090 del device ADS-B remoto (es. http://192.168.1.23/tar1090/)."""
    a = (cfg or {}).get("adsb") or {}
    host = a.get("host")
    if not host:
        return None
    return f"http://{host}/tar1090/"




_ADSB_MISSING = ("readsb non installato: esegui `bash setup_packet.sh` (installa readsb dal "
                 "repo wiedehopf) oppure `sudo bash -c \"$(wget -qO - "
                 "https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh)\"`")


def _adsb_exe():
    """Eseguibile del collettore ADS-B: readsb (preferito) o dump1090-fa."""
    return _which("readsb") or _which("dump1090-fa")


def adsb_collector_running() -> list[int]:
    """PID del collettore ADS-B locale (readsb del servizio)."""
    try:
        out = subprocess.run(["pgrep", "-x", "readsb"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in out.split() if x.isdigit()]


_READSB_DEFAULTS = Path("/etc/default/readsb")


def _sudo(interactive: bool) -> list[str]:
    """`sudo -n` (non interattivo, TUI/GUI) oppure `sudo` con prompt (CLI in terminale)."""
    return ["sudo"] if interactive else ["sudo", "-n"]


def apply_adsb_connector(host: str, port: int, proto: str, interactive: bool = False) -> dict:
    """Aggiunge `--net-connector host,port,proto` al readsb locale e lo riavvia.

    Così il **tar1090 locale** mostra anche gli aerei del feed remoto (30003/30005).
    Modifica `/etc/default/readsb` (con backup) e fa `systemctl restart readsb`.
    `interactive=True` (CLI): usa `sudo` normale, chiedendo la password nel terminale.
    """
    sud = _sudo(interactive)
    if not host:
        return {"ok": False, "detail": "host mancante"}
    target = f"{host},{int(port)},{proto}"
    p = _READSB_DEFAULTS
    try:
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
    except OSError as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    changed = False
    if (f"--net-connector {target}" in text or f"--net-connector={target}" in text):
        pass
    else:
        changed = True
        lines = text.splitlines()
        out: list[str] = []
        found = False
        for ln in lines:
            if ln.startswith("NET_OPTIONS="):
                found = True
                val = ln[len("NET_OPTIONS="):].strip().strip('"')
                parts = val.split()
                keep: list[str] = []
                i = 0
                while i < len(parts):
                    if parts[i] == "--net-connector":
                        i += 2
                        continue
                    if parts[i].startswith("--net-connector="):
                        i += 1
                        continue
                    keep.append(parts[i])
                    i += 1
                ln = 'NET_OPTIONS="' + " ".join(keep + ["--net-connector", target]) + '"'
            out.append(ln)
        if not found:
            out.append(f'NET_OPTIONS="--net --net-connector {target}"')
        text = "\n".join(out) + "\n"
        try:
            subprocess.run(sud + ["cp", str(p), str(p) + ".bak"],
                           capture_output=True, timeout=30 if interactive else 5)
            w = subprocess.run(sud + ["tee", str(p)], input=text.encode(),
                               capture_output=True, timeout=30 if interactive else 5)
        except (OSError, subprocess.SubprocessError) as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)}
        if w.returncode != 0:
            return {"ok": False,
                    "detail": "serve sudo per /etc/default/readsb: aggiungi a mano "
                              f"`--net-connector {target}` in NET_OPTIONS e "
                              "'sudo systemctl restart readsb'"}
    try:
        r2 = subprocess.run(sud + ["systemctl", "restart", "readsb"],
                            capture_output=True, timeout=30 if interactive else 10)
        if r2.returncode != 0:
            return {"ok": False,
                    "detail": "config aggiornata ma serve 'sudo systemctl restart readsb'"}
    except (OSError, subprocess.SubprocessError) as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "changed": changed,
            "detail": f"readsb collegato al feed {target} · viewer {TAR1090_URL}"}


def start_adsb_client(cfg: dict) -> dict:
    """Collega il readsb locale (tar1090) al feed ADS-B remoto (30003/30005)."""
    a = (cfg or {}).get("adsb") or {}
    host = a.get("host")
    if not host:
        return {"ok": False, "detail": "nessun feed ADS-B: SCAN RETE → ATTIVA → scegli 30003/30005"}
    if not _adsb_exe():
        return {"ok": False, "detail": _ADSB_MISSING}
    port = int(a.get("port") or 30005)
    proto = _adsb_proto(port, a.get("protocol"))
    r = apply_adsb_connector(host, port, proto)
    if not r.get("ok"):
        return r
    return {"ok": True, "detail": r["detail"], "url": TAR1090_URL}


def adsb_location(cfg: dict):
    """(lat, lon) del ricevitore ADS-B: `identity.lat/lon` o dal QRA `identity.locator`."""
    from . import locator
    return locator.origin(cfg or {})


def apply_adsb_location(cfg: dict, interactive: bool = False,
                        restart_if_unchanged: bool = True) -> dict:
    """Scrive `--lat <lat> --lon <lon>` in RECEIVER_OPTIONS di /etc/default/readsb e riavvia.

    Senza coordinate readsb non scrive `lat/lon` in `receiver.json` e **tar1090** apre sul
    suo centro di default (New York). Con `--lat/--lon` il viewer centra sulla stazione.
    `restart_if_unchanged=False`: riavvia solo se la config è cambiata.
    """
    latlon = adsb_location(cfg)
    if not latlon:
        return {"ok": False,
                "detail": "coordinate mancanti: imposta il QRA (`identity.locator`) o "
                          "`identity.lat`/`identity.lon` in CONFIGURAZIONE → IDENTITÀ"}
    lat, lon = round(float(latlon[0]), 4), round(float(latlon[1]), 4)
    sud = _sudo(interactive)
    p = _READSB_DEFAULTS
    try:
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
    except OSError as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    changed = False
    if f"--lat {lat}" in text and f"--lon {lon}" in text:
        pass
    else:
        changed = True
        lines = text.splitlines()
        out: list[str] = []
        found = False
        for ln in lines:
            if ln.startswith("RECEIVER_OPTIONS="):
                found = True
                val = ln[len("RECEIVER_OPTIONS="):].strip().strip('"')
                parts = val.split()
                keep: list[str] = []
                i = 0
                while i < len(parts):
                    if parts[i] in ("--lat", "--lon"):
                        i += 2
                        continue
                    if parts[i].startswith("--lat=") or parts[i].startswith("--lon="):
                        i += 1
                        continue
                    keep.append(parts[i])
                    i += 1
                ln = ('RECEIVER_OPTIONS="'
                      + " ".join(keep + ["--lat", str(lat), "--lon", str(lon)]) + '"')
            out.append(ln)
        if not found:
            out.append(f'RECEIVER_OPTIONS="--lat {lat} --lon {lon}"')
        text = "\n".join(out) + "\n"
        try:
            subprocess.run(sud + ["cp", str(p), str(p) + ".bak"],
                           capture_output=True, timeout=30 if interactive else 5)
            w = subprocess.run(sud + ["tee", str(p)], input=text.encode(),
                               capture_output=True, timeout=30 if interactive else 5)
        except (OSError, subprocess.SubprocessError) as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)}
        if w.returncode != 0:
            return {"ok": False,
                    "detail": "serve sudo per /etc/default/readsb: aggiungi a mano "
                              f"`--lat {lat} --lon {lon}` in RECEIVER_OPTIONS e "
                              "'sudo systemctl restart readsb'"}
    if not changed and not restart_if_unchanged:
        return {"ok": True, "changed": False,
                "detail": f"readsb già posizionato su {lat}, {lon} · viewer {TAR1090_URL}"}
    try:
        r2 = subprocess.run(sud + ["systemctl", "restart", "readsb"],
                            capture_output=True, timeout=30 if interactive else 10)
        if r2.returncode != 0:
            return {"ok": False,
                    "detail": "config aggiornata ma serve 'sudo systemctl restart readsb'"}
    except (OSError, subprocess.SubprocessError) as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "changed": changed,
            "detail": f"readsb posizionato su {lat}, {lon} · viewer {TAR1090_URL}"}


_RTL_RULE_PATH = "/etc/udev/rules.d/rtl-sdr.rules"
_RTL_RULE_LINES = [
    "# RTL-SDR (dongle ADS-B/SDR) al gruppo plugdev — packetRadio",
    'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2838", '
    'MODE="0660", GROUP="plugdev"',
    'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2832", '
    'MODE="0660", GROUP="plugdev"',
    'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2831", '
    'MODE="0660", GROUP="plugdev"',
    'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2830", '
    'MODE="0660", GROUP="plugdev"',
]
_READSB_UNITS = ("/etc/systemd/system/readsb.service",
                 "/usr/lib/systemd/system/readsb.service",
                 "/lib/systemd/system/readsb.service")


def adsb_service_user() -> str:
    """Utente del servizio readsb (`User=` nel unit, di solito `readsb`)."""
    for u in _READSB_UNITS:
        try:
            txt = Path(u).read_text(encoding="utf-8")
        except OSError:
            continue
        for ln in txt.splitlines():
            if ln.strip().startswith("User="):
                return ln.split("=", 1)[1].strip()
    return ""


def adsb_perms_fix(interactive: bool = False) -> dict:
    """Ripara i permessi del dongle SDR per readsb.service (servizio come utente `readsb`).

    Causa tipica del servizio in **auto-restart**: readsb gira come `User=readsb` ma udev
    assegna il dongle a un altro gruppo (es. `kismet`) → "Permission denied" sul device.
    Qui: regola udev 0bda:283x → gruppo `plugdev`, utente del servizio in `plugdev`,
    reload+trigger udev e `systemctl restart readsb` (un solo `sudo`, una password).
    """
    sud = _sudo(interactive)
    svc_user = adsb_service_user()
    rule = "\n".join(_RTL_RULE_LINES) + "\n"
    try:
        current = Path(_RTL_RULE_PATH).read_text(encoding="utf-8")
    except OSError:
        current = ""
    parts: list[str] = []
    if current.strip() != rule.strip():
        q = " ".join(shlex.quote(ln) for ln in _RTL_RULE_LINES)
        parts.append(f"printf '%s\\n' {q} > {shlex.quote(_RTL_RULE_PATH)}")
        parts.append(f"chmod 0644 {shlex.quote(_RTL_RULE_PATH)}")
    if svc_user and svc_user != "root":
        parts.append(f"usermod -aG plugdev {shlex.quote(svc_user)}")
    parts.append("udevadm control --reload-rules || true")
    parts.append("udevadm trigger --action=change --subsystem-match=usb || true")
    parts.append("systemctl restart readsb")
    script = "; ".join(parts)
    try:
        r = subprocess.run(sud + ["bash", "-c", script], capture_output=True,
                           timeout=60 if interactive else 20)
    except (OSError, subprocess.SubprocessError) as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    if r.returncode != 0:
        err = (r.stderr or b"").decode(errors="replace").strip().splitlines()
        msg = err[-1] if err else f"rc={r.returncode}"
        return {"ok": False,
                "detail": "permessi non applicati (serve sudo): " + msg +
                          f" · manuale: sudo bash -c \"{script}\""}
    time.sleep(1.5)
    if adsb_collector_running():
        return {"ok": True, "detail": f"readsb attivo (dongle SDR, utente "
                                     f"'{svc_user or '?'}' in plugdev) → {TAR1090_URL}",
                "url": TAR1090_URL}
    return {"ok": False,
            "detail": "permessi aggiornati ma readsb non parte ancora: controlla "
                      "'journalctl -u readsb' (dongle occupato da altro processo SDR?)"}


def start_adsb_local(cfg: dict) -> dict:
    """ADS-B da dongle locale: readsb.service (già attivo, 1090 MHz) + viewer tar1090."""
    if not _adsb_exe():
        return {"ok": False, "detail": _ADSB_MISSING}
    # posiziona readsb (--lat/--lon) dal config: senza coordinate tar1090 apre a New York
    loc = apply_adsb_location(cfg, restart_if_unchanged=False)
    note = "" if loc.get("ok") else f" · posizione: {loc.get('detail')}"
    if not adsb_collector_running():
        try:
            subprocess.run(["sudo", "-n", "systemctl", "start", "readsb"],
                           capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        time.sleep(1.0)
    if adsb_collector_running():
        return {"ok": True, "detail": f"readsb attivo (dongle 1090) → {TAR1090_URL}{note}",
                "url": TAR1090_URL}
    return {"ok": False,
            "detail": "readsb non attivo: il servizio gira come utente 'readsb' e spesso "
                      "non ha accesso al dongle → esegui `packetradio adsb-perms` "
                      "(regola udev + gruppo plugdev); coordinate/QRA del viewer: "
                      "`packetradio adsb-loc`; altrimenti 'sudo systemctl start readsb'"
                      + note,
            "url": TAR1090_URL}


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
