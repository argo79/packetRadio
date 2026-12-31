"""Controllo RNode / Heltec LoRa tramite rnodeconf (TNC seriale, WiFi, firmware)."""
from __future__ import annotations

import shutil
import subprocess


def _exe():
    e = shutil.which("rnodeconf")
    if e:
        return e
    from pathlib import Path
    p = Path.home() / ".local" / "bin" / "rnodeconf"
    return str(p) if p.is_file() else None


def _run(args: list[str], timeout: int = 45) -> dict:
    exe = _exe()
    if not exe:
        return {"ok": False, "detail": "rnodeconf non trovato (pipx install rnodeconf / pip install rnodeconf)"}
    try:
        p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": "timeout"}
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    low = out.lower()
    ok = p.returncode == 0 and "could not open" not in low and "exception" not in low
    return {"ok": ok, "detail": out[-1200:] or f"rc={p.returncode}"}


def info(port: str) -> dict:
    return _run(["-i", port])


def config(port: str) -> dict:
    return _run(["-c", port])


def tnc_mode(port: str) -> dict:
    """Modalità TNC (KISS seriale)."""
    return _run(["-T", port])


def tnc_with_params(port: str, rnode_cfg: dict) -> dict:
    """Applica i parametri TNC (freq/bw/txp/sf/cr) dalla config, poi imposta -T."""
    r = rnode_cfg or {}
    args = []
    for k, opt in (("tnc_freq", "--freq"), ("tnc_bw", "--bw"), ("tnc_txp", "--txp"),
                   ("tnc_sf", "--sf"), ("tnc_cr", "--cr")):
        v = r.get(k)
        if v not in (None, ""):
            args += [opt, str(v)]
    if args:
        args.append(port)
        res = _run(args)
        if not res["ok"]:
            return res
    return tnc_mode(port)


def normal_mode(port: str) -> dict:
    """Modalità RNode normale (host/Reticulum)."""
    return _run(["-N", port])


def wifi(port: str, mode: str, ssid: str | None = None, psk: str | None = None) -> dict:
    """WiFi: mode = OFF | AP | STATION; opz. ssid/psk."""
    args = ["-w", mode]
    if ssid:
        args += ["--ssid", ssid]
    if psk:
        args += ["--psk", psk]
    args.append(port)
    return _run(args)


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
    args.append(port)
    return _run(args)


def eeprom_backup(port: str) -> dict:
    return _run(["--eeprom-backup", port])


def firmware_update(port: str) -> dict:
    return _run(["-u", port], timeout=300)
