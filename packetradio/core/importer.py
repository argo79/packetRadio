"""Migrazione: importa i valori dai file esistenti nel profilo centralizzato."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import config as C


def _kv(text: str) -> dict:
    """Coppie CHIAVE valore da un file Direwolf (ignora commenti e righe vuote)."""
    out: dict = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 1)
        if len(parts) == 2:
            out[parts[0].upper()] = parts[1].strip()
    return out


def _sh(text: str) -> dict:
    """Assegnamenti KEY="value" / KEY=value da packetnet.conf."""
    d: dict = {}
    for m in re.finditer(r'^\s*([A-Z_][A-Z0-9_]*)="?([^"\n]*)"?', text, re.M):
        d[m.group(1)] = m.group(2)
    return d


def import_into(cfg: dict) -> dict:
    """Riempie ``cfg`` con i valori trovati nei file personali esistenti (merge)."""
    home = Path.home()
    from .gen import repo_root
    repo = repo_root()

    # --- direwolf.conf ---
    dw = home / "direwolf.conf"
    if dw.is_file():
        text = dw.read_text(errors="replace")
        kv = _kv(text)
        if kv.get("ADEVICE"):
            cfg["audio"]["device"] = kv["ADEVICE"]
        if kv.get("MODEM"):
            try:
                cfg["audio"]["modem"] = int(kv["MODEM"].split()[0])
            except ValueError:
                pass
        if kv.get("PTT"):
            toks = kv["PTT"].split()
            cfg["audio"]["ptt"] = toks[0]
            hid, gpio = "", ""
            for t in toks[1:]:
                if t.startswith("/dev/hidraw"):
                    hid = t
                elif t.isdigit():
                    gpio = t
            if hid:
                cfg["audio"]["ptt_hid"] = f"{hid} {gpio}".strip()
        if kv.get("MYCALL"):
            cfg["identity"]["callsign_aprs"] = kv["MYCALL"]
        if kv.get("IGSERVER"):
            cfg["aprs"]["igserver"] = kv["IGSERVER"]
        if kv.get("IGLOGIN"):
            toks = kv["IGLOGIN"].split()
            if toks:
                cfg["identity"]["callsign"] = toks[0].split("-")[0]
                if len(toks) > 1 and toks[1].isdigit():
                    cfg["identity"]["aprs_passcode"] = toks[1]
        for line in text.splitlines():
            s = line.strip()
            if s.upper().startswith("PBEACON"):
                m = re.search(r"lat=(\S+)", s)
                if m:
                    cfg["aprs"]["lat"] = m.group(1)
                m = re.search(r"long=(\S+)", s)
                if m:
                    cfg["aprs"]["lon"] = m.group(1)
                m = re.search(r'comment="([^"]*)"', s)
                if m:
                    words = m.group(1).strip().split()
                    cfg["aprs"]["comment"] = words[-1] if words else "iGate"
                if "sendto=IG" not in s:
                    cfg["aprs"]["beacon_rf"] = True

    # --- configs/packetnet.conf ---
    pn = C.CONFIG_DIR / "packetnet.conf"
    if not pn.is_file():
        pn = repo / "configs" / "packetnet.conf"
    if pn.is_file():
        d = _sh(pn.read_text(errors="replace"))
        if d.get("CALLSIGN"):
            cfg["identity"]["callsign"] = d["CALLSIGN"].split("-")[0]
        if d.get("SSID", "").isdigit():
            cfg["packet_ip"]["ssid"] = int(d["SSID"])
        if d.get("NODE_IP"):
            cfg["packet_ip"]["ip"] = d["NODE_IP"]
        if d.get("SUBNET"):
            cfg["packet_ip"]["subnet"] = d["SUBNET"]
        if d.get("PEER_IP"):
            cfg["packet_ip"]["peer_ip"] = d["PEER_IP"]
        if d.get("PEER_CALLSIGN"):
            cfg["packet_ip"]["peer_callsign"] = d["PEER_CALLSIGN"]
        if d.get("FREQ_MHZ"):
            cfg["packet_ip"]["freq_mhz"] = d["FREQ_MHZ"]
        if d.get("BAUD"):
            cfg["packet_ip"]["baud"] = d["BAUD"]
        for key, ck in (("TXDELAY", "txdelay"), ("TXTAIL", "txtail"), ("PERSIST", "persist"),
                        ("SLOTTIME", "slottime"), ("FILTER_MULTICAST", "filter_multicast")):
            if d.get(key, "").isdigit():
                cfg["packet_ip"][ck] = int(d[key])
        if d.get("KISS_HOST"):
            cfg["packet_ip"]["kiss_host"] = d["KISS_HOST"]
        if d.get("KISS_PORT", "").isdigit():
            cfg["packet_ip"]["kiss_port"] = int(d["KISS_PORT"])
        if d.get("KISS_MODE"):
            cfg["packet_ip"]["kiss_mode"] = d["KISS_MODE"]
            cfg["transport"]["mode"] = "serial-tnc" if d["KISS_MODE"] == "serial" else "direwolf"
        if d.get("KISS_SERIAL"):
            cfg["transport"]["serial_port"] = d["KISS_SERIAL"]
        if d.get("KISS_BAUD", "").isdigit():
            cfg["transport"]["serial_baud"] = int(d["KISS_BAUD"])

    # --- ~/.config/pat/config.json ---
    pat = home / ".config" / "pat" / "config.json"
    if pat.is_file():
        try:
            p = json.loads(pat.read_text(errors="replace"))
        except ValueError:
            p = {}
        if p.get("mycall"):
            mc = str(p["mycall"])
            base, _, ssid_s = mc.partition("-")
            cfg["identity"]["callsign"] = base
            cfg["winlink"]["ssid"] = int(ssid_s) if ssid_s.isdigit() else 0
        if p.get("locator"):
            cfg["identity"]["locator"] = p["locator"]
        eng = (p.get("ax25") or {}).get("engine")
        if eng:
            cfg["winlink"]["engine"] = eng
        addr = (p.get("agwpe") or {}).get("addr")
        if addr:
            cfg["winlink"]["agwpe_addr"] = addr
        if isinstance(p.get("listen"), list):
            cfg["winlink"]["listen_ax25"] = "ax25" in p["listen"]
        if p.get("secure_login_password"):
            cfg["winlink"]["password"] = p["secure_login_password"]

    # --- configs/reticulum-kiss-interface.txt ---
    rns = C.CONFIG_DIR / "reticulum-kiss-interface.txt"
    if not rns.is_file():
        rns = repo / "configs" / "reticulum-kiss-interface.txt"
    if rns.is_file():
        t = rns.read_text(errors="replace")
        if re.search(r"enabled\s*=\s*yes", t):
            cfg["reticulum"]["enabled"] = True
        m = re.search(r"speed\s*=\s*(\d+)", t)
        if m:
            cfg["reticulum"]["kiss_speed"] = int(m.group(1))

    return cfg


def import_and_save(cfg: dict):
    import_into(cfg)
    p = C.save_config(cfg)
    return cfg, p