"""Controllo RNode / Heltec LoRa tramite rnodeconf (TNC seriale, WiFi, firmware)."""
from __future__ import annotations

import re
import shutil
import subprocess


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


def info(port: str) -> dict:
    return _run(["-i", port])


def config(port: str) -> dict:
    return _run(["-c", port])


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
    args.append(port)
    r = _run(args, timeout=25)
    if r["ok"]:
        r["detail"] = "TNC attivato (rnodeconf -T) · " + r["detail"]
    return r


def tnc_with_params(port: str, rnode_cfg: dict) -> dict:
    """Applica i parametri TNC (freq/bw/txp/sf/cr) dalla config e attiva il TNC."""
    r = rnode_cfg or {}
    return tnc_mode(port, r.get("tnc_freq"), r.get("tnc_bw"), r.get("tnc_txp"),
                    r.get("tnc_sf"), r.get("tnc_cr"))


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
    return _run(["-u", port], timeout=300, nocheck=False)
