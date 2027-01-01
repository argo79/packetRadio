"""Invio pacchetti APRS via KISS TCP (Direwolf): posizione / SOS d'emergenza."""
from __future__ import annotations

import socket

from . import config as C


def _enc_addr(full: str, last: bool) -> bytes:
    base, _, ss = full.upper().partition("-")
    ssid = int(ss) if ss.isdigit() else 0
    b = base[:6].ljust(6)
    out = bytes((ord(c) & 0x7F) << 1 for c in b)
    sb = 0x60 | (ssid & 0x0F) | (1 if last else 0)
    return out + bytes([sb])


def build_ui(src: str, dst: str, info: str) -> bytes:
    """Frame AX.25 UI (control 0x03, PID 0xF0) con info APRS."""
    return _enc_addr(dst, False) + _enc_addr(src, True) + bytes([0x03, 0xF0]) + \
        info.encode("latin-1", "replace")


def _kiss_escape(data: bytes) -> bytes:
    out = bytearray()
    for b in data:
        if b == 0xC0:
            out += bytes([0xDB, 0xDC])
        elif b == 0xDB:
            out += bytes([0xDB, 0xDD])
        else:
            out.append(b)
    return bytes(out)


def kiss_frame(payload: bytes) -> bytes:
    return b"\xC0\x00" + _kiss_escape(payload) + b"\xC0"


def send_aprs(cfg: dict, info: str, host: str = "127.0.0.1", port: int | None = None) -> dict:
    i = cfg["identity"]
    src = i.get("callsign_aprs") or C.call_with_ssid(i.get("callsign"), i.get("ssid"))
    dst = "APRS"
    port = int(port or cfg.get("packet_ip", {}).get("kiss_port") or 8001)
    frame = kiss_frame(build_ui(src, dst, info))
    try:
        with socket.create_connection((host, port), timeout=5) as s:
            s.sendall(frame)
    except OSError as e:
        return {"ok": False, "detail": f"Direwolf KISS {host}:{port} non raggiungibile: {e}"}
    return {"ok": True, "detail": f"APRS inviato {src} -> {dst}: {info[:48]}"}


def position(cfg: dict, comment: str | None = None) -> dict:
    lat = str(cfg["aprs"].get("lat", "")).replace("^", "")
    lon = str(cfg["aprs"].get("lon", "")).replace("^", "")
    if not lat or not lon:
        return {"ok": False, "detail": "aprs.lat / aprs.lon mancanti (CONFIG)"}
    cmt = comment or cfg["aprs"].get("comment") or "packetRadio"
    return send_aprs(cfg, f"!{lat}/{lon}>{cmt}")


def sos(cfg: dict, note: str = "SOS EMERGENCY") -> dict:
    return position(cfg, comment=note)
