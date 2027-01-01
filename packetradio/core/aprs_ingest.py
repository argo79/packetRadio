"""Ingest APRS: posizioni da Direwolf (log) e da periferiche KISS TCP (Guzman/LoRa).

Riempie uno store `STATIONS` (call -> {lat, lon, comment, source, ts}) usato da
mappa (GUI) e lista stazioni (TUI).
"""
from __future__ import annotations

import socket
import time

from . import positions

STATIONS: dict[str, dict] = {}
FEND = 0xC0


def _unescape(b: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(b):
        if b[i] == 0xDB and i + 1 < len(b):
            out.append(0xDC if b[i + 1] == 0xDC else 0xDD if b[i + 1] == 0xDD else b[i + 1])
            i += 2
        else:
            out.append(b[i])
            i += 1
    return bytes(out)


def _ax25(frame: bytes):
    """(src_call, info) da un frame AX.25 UI, oppure (None, None)."""
    if len(frame) < 17 or frame[13] != 0x03:
        return None, None
    call = "".join(chr((b >> 1) & 0x7F) for b in frame[7:13]).strip()
    return call, frame[16:].decode("latin-1", "replace")


def read_kiss(host: str, port: int, seconds: float = 2.0) -> list[dict]:
    """Legge frame KISS per ``seconds`` secondi e ritorna le stazioni APRS decodificate."""
    res: list[dict] = []
    try:
        s = socket.create_connection((host, int(port)), timeout=3)
    except OSError:
        return res
    s.settimeout(0.5)
    buf = b""
    end = time.time() + seconds
    try:
        while time.time() < end:
            try:
                data = s.recv(4096)
            except socket.timeout:
                continue
            if not data:
                break
            buf += data
            while FEND in buf:
                i = buf.index(FEND)
                chunk, buf = buf[:i], buf[i + 1:]
                if not chunk:
                    continue
                payload = _unescape(chunk[1:])  # salta il byte comando KISS
                call, info = _ax25(payload)
                if not call or not info:
                    continue
                pos = positions.parse_aprs_payload(info)
                if pos:
                    res.append({"call": call, "lat": pos[0], "lon": pos[1],
                                "comment": info[:60]})
    finally:
        s.close()
    return res


def collect(cfg: dict, kiss_seconds: float = 1.5) -> dict:
    """Raccoglie stazioni da Direwolf (log) + periferiche APRS (KISS TCP) e aggiorna STATIONS."""
    srcs: list[dict] = []
    try:
        for st in positions.from_direwolf(2000):
            srcs.append(dict(st, source="RF"))
    except Exception:  # noqa: BLE001
        pass
    for d in (cfg.get("devices") or []):
        if d.get("type") == "lora-aprs" and d.get("host"):
            for st in read_kiss(d["host"], d.get("port") or 8001, kiss_seconds):
                srcs.append(dict(st, source="LoRa"))
    now = time.time()
    for st in srcs:
        st["ts"] = now
        STATIONS[st["call"]] = st
    return STATIONS
