"""Controllo RNode / Heltec LoRa tramite rnodeconf (TNC seriale, WiFi, firmware)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import termios
import time
import tty


def _exe():
    e = shutil.which("rnodeconf")
    if e:
        return e
    from pathlib import Path
    p = Path.home() / ".local" / "bin" / "rnodeconf"
    return str(p) if p.is_file() else None


def _run(args: list[str], timeout: int = 20, nocheck: bool = True) -> dict:
    exe = _exe()
    if not exe:
        return {"ok": False, "detail": "rnodeconf non trovato (pipx install rnodeconf / pip install rnodeconf)"}
    full = (["--nocheck", *args] if nocheck else list(args))
    try:
        p = subprocess.run([exe, *full], capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": "timeout"}
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    low = out.lower()
    ok = p.returncode == 0 and "could not open" not in low and "exception" not in low
    return {"ok": ok, "detail": out[-1200:] or f"rc={p.returncode}"}


_RNODE_VIDS = ("303a", "0403", "10c4", "1a86")  # Espressif, FTDI, CP210x, CH340

# default TNC: Meshtastic EU "Medium Fast" 869.525 MHz
TNC_DEFAULTS = {"tnc_freq": "869525000", "tnc_bw": "250000", "tnc_txp": "14",
                "tnc_sf": "9", "tnc_cr": "5"}


def default_tnc_params() -> dict:
    """Default parametri TNC (Meshtastic Medium Fast EU 869.525 MHz)."""
    return dict(TNC_DEFAULTS)


def find_port() -> str | None:
    """Cerca una porta seriale di RNode per VID USB (utile dopo un reset/ri-enumero)."""
    try:
        from . import hardware
        vmap = hardware.usb_tty_map()
    except Exception:  # noqa: BLE001
        return None
    for dev, vidpid in vmap.items():
        if (vidpid or "").split(":")[0].lower() in _RNODE_VIDS:
            return dev
    return None


def resolve_port(configured: str | None = None) -> str:
    """Usa la porta configurata se esiste, altrimenti trova l'RNode per VID."""
    if configured and os.path.exists(configured):
        return configured
    return find_port() or configured or "/dev/ttyACM0"


def _wait_port(port: str | None = None, timeout: float = 8.0) -> str | None:
    """Attende che l'RNode (ri)compaia dopo un reset; ritorna la porta attuale."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port and os.path.exists(port):
            return port
        p = find_port()
        if p:
            return p
        time.sleep(0.3)
    return port if (port and os.path.exists(port)) else find_port()


def leave(port: str | None = None) -> dict:
    """Invia il comando KISS LEAVE all'RNode (libera lo stato 'host connected').

    Serve perché su Linux ``rnodeconf`` non manda LEAVE all'uscita (solo su Windows),
    lasciando il display bloccato su 'connesso'. Frame: C0 0A FF C0.
    """
    p = resolve_port(port)
    try:
        fd = os.open(p, os.O_RDWR | os.O_NOCTTY)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    old = None
    try:
        try:
            old = termios.tcgetattr(fd)
            tty.setraw(fd)
        except Exception:  # noqa: BLE001
            pass
        os.write(fd, bytes([0xC0, 0x0A, 0xFF, 0xC0]))
        time.sleep(0.3)
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    finally:
        if old is not None:
            try:
                termios.tcsetattr(fd, termios.TCSANOW, old)
            except Exception:  # noqa: BLE001
                pass
        os.close(fd)
    return {"ok": True, "detail": "LEAVE inviato (RNode liberato)"}


def info(port: str) -> dict:
    p = resolve_port(port)
    r = _run(["-i", p])
    leave(p)
    return r


def config(port: str) -> dict:
    p = resolve_port(port)
    r = _run(["-c", p])
    leave(p)
    return r


def freq_range(port: str) -> tuple[int, int] | None:
    """Range di frequenza del device in Hz, letto da ``rnodeconf -i`` (o None)."""
    r = info(port)
    m = re.search(r"Frequency range\s*:\s*([\d.]+)\s*MHz\s*-\s*([\d.]+)\s*MHz", r.get("detail", ""))
    if not m:
        return None
    return int(float(m.group(1)) * 1_000_000), int(float(m.group(2)) * 1_000_000)


def tnc_mode(port: str, freq=None, bw=None, txp=None, sf=None, cr=None) -> dict:
    """Attiva la modalità TNC in un colpo solo: ``-T`` INSIEME ai parametri.

    ``rnodeconf -T`` da solo chiede interattivamente freq/bw/txp/sf/cr (si
    bloccherebbe); passandoli sulla riga di comando non chiede nulla ed esce.
    """
    missing = [n for n, v in (("freq", freq), ("bw", bw), ("txp", txp),
                              ("sf", sf), ("cr", cr)) if v in (None, "")]
    if missing:
        return {"ok": False,
                "detail": "servono i parametri TNC: " + ", ".join(missing)
                          + " (config rnode.tnc_* o opzioni CLI)"}
    try:
        rng = freq_range(port)
        fhz = float(str(freq))
    except (TypeError, ValueError):
        rng, fhz = None, None
    except Exception:  # noqa: BLE001
        rng, fhz = None, None
    if rng and fhz is not None and not (rng[0] <= fhz <= rng[1]):
        return {"ok": False,
                "detail": f"frequenza {fhz / 1e6:.4f} MHz fuori banda del device "
                          f"({rng[0] / 1e6:.1f}-{rng[1] / 1e6:.1f} MHz)"}
    args = ["-T"]
    for opt, val in (("--freq", freq), ("--bw", bw), ("--txp", txp),
                     ("--sf", sf), ("--cr", cr)):
        args += [opt, str(val)]
    port = resolve_port(port)
    args.append(port)
    r = _run(args, timeout=25)
    if r["ok"]:
        # setTNCMode() fa hard_reset: la seriale USB si re-enumera (spesso cambia path)
        newp = _wait_port(port, 8.0)
        extra = f" · porta ora {newp}" if (newp and newp != port) else ""
        r["port"] = newp or port
        r["detail"] = (f"TNC attivato (rnodeconf -T) · {freq}Hz bw{bw} txp{txp} sf{sf} cr{cr} · "
                       "display = airtime in TNC; per info usa NORMAL" + extra + " · " + r["detail"])
    return r


def tnc_with_params(port: str, rnode_cfg: dict) -> dict:
    """Parametri TNC dalla config; se vuoti usa i default (Meshtastic Medium Fast)."""
    r = rnode_cfg or {}
    d = TNC_DEFAULTS
    return tnc_mode(port,
                    r.get("tnc_freq") or d["tnc_freq"],
                    r.get("tnc_bw") or d["tnc_bw"],
                    r.get("tnc_txp") or d["tnc_txp"],
                    r.get("tnc_sf") or d["tnc_sf"],
                    r.get("tnc_cr") or d["tnc_cr"])


def normal_mode(port: str) -> dict:
    """Modalità RNode normale (host/Reticulum): il display torna a mostrare le info."""
    p = resolve_port(port)
    r = _run(["-N", p])
    if r["ok"]:
        r["detail"] = "NORMAL mode (display = info/device check) · " + r["detail"]
    leave(p)
    return r


def bt_on(port: str) -> dict:
    """Bluetooth ON (``rnodeconf -b``). Pin di pairing di default: 123456."""
    p = resolve_port(port)
    r = _run(["-b", p])
    if r["ok"]:
        r["detail"] = "Bluetooth ON (PIN 123456) · " + r["detail"]
    leave(p)
    return r


def bt_off(port: str) -> dict:
    """Bluetooth OFF (``rnodeconf -B``)."""
    p = resolve_port(port)
    r = _run(["-B", p])
    leave(p)
    return r


def bt_pair(port: str) -> dict:
    """Modalità pairing Bluetooth (``rnodeconf -p``); PIN di default 123456."""
    p = resolve_port(port)
    r = _run(["-p", p])
    if r["ok"]:
        r["detail"] = "pairing Bluetooth attivo (PIN 123456) · " + r["detail"]
    leave(p)
    return r


def wifi(port: str, mode: str, ssid: str | None = None, psk: str | None = None) -> dict:
    """WiFi: mode = OFF | AP | STATION; opz. ssid/psk."""
    args = ["-w", mode]
    if ssid:
        args += ["--ssid", ssid]
    if psk:
        args += ["--psk", psk]
    p = resolve_port(port)
    args.append(p)
    r = _run(args)
    leave(p)
    return r


def tnc_radio(port: str, freq=None, bw=None, txp=None, sf=None, cr=None) -> dict:
    """Parametri radio per modalità TNC (Hz, Hz, dBm, SF 7-12, CR 5-8)."""
    args = []
    if freq:
        args += ["--freq", str(freq)]
    if bw:
        args += ["--bw", str(bw)]
    if txp:
        args += ["--txp", str(txp)]
    if sf:
        args += ["--sf", str(sf)]
    if cr:
        args += ["--cr", str(cr)]
    p = resolve_port(port)
    args.append(p)
    r = _run(args)
    leave(p)
    return r


def eeprom_backup(port: str) -> dict:
    return _run(["--eeprom-backup", resolve_port(port)])


def firmware_update(port: str) -> dict:
    return _run(["-u", resolve_port(port)], timeout=300, nocheck=False)
