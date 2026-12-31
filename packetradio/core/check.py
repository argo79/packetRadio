"""Validazione pre-avvio della configurazione (packetradio check)."""
from __future__ import annotations

import json
from pathlib import Path

from .gen import targets


def check(cfg: dict) -> list[str]:
    """Ritorna la lista dei problemi trovati (vuota = tutto ok)."""
    problems: list[str] = []
    i = cfg.get("identity", {}) or {}
    call = str(i.get("callsign") or "").strip()
    if not call or call.upper() == "N0CALL":
        problems.append("identity.callsign non impostato (N0CALL)")
    if cfg.get("aprs", {}).get("enabled") and not i.get("aprs_passcode"):
        problems.append("aprs.enabled=true ma identity.aprs_passcode e' vuoto")
    if not (cfg.get("audio", {}) or {}).get("device"):
        problems.append("audio.device mancante")

    t = targets()

    dw = Path(t["direwolf"])
    if not dw.is_file():
        problems.append(f"manca {dw}")
    else:
        txt = dw.read_text(errors="replace")
        if "MYCALL" not in txt:
            problems.append("direwolf.conf: MYCALL mancante")
        if not any(l.strip().upper().startswith("ADEVICE") for l in txt.splitlines()):
            problems.append("direwolf.conf: ADEVICE mancante")

    pat = Path(t["pat"])
    if not pat.is_file():
        problems.append(f"manca {pat}")
    else:
        try:
            p = json.loads(pat.read_text(errors="replace"))
            if not p.get("mycall"):
                problems.append("pat config: mycall mancante")
            if not p.get("locator"):
                problems.append("pat config: locator mancante")
            if not p.get("secure_login_password"):
                problems.append("pat config: secure_login_password vuoto")
        except ValueError:
            problems.append(f"{pat}: JSON non valido")

    pn = Path(t["packetnet"])
    if pn.is_file():
        txt = pn.read_text(errors="replace")
        for k in ("NODE_IP", "SUBNET", "CALLSIGN"):
            if f'{k}="' not in txt:
                problems.append(f"packetnet.conf: {k} mancante")
    return problems
