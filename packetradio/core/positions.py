"""Raccolta posizioni APRS da più sorgenti (Direwolf, LoRa APRS KISS TCP)."""
from __future__ import annotations

import re
import socket

from . import process

_LAT = re.compile(r"(\d{2})(\d{2}\.\d+)([NS])")
_LON = re.compile(r"(\d{3})(\d{2}\.\d+)([EW])")


def _deg(a, b, h):
    v = int(a) + float(b) / 60.0
    return -v if h in ("S", "W") else v


def parse_aprs_payload(payload: str):
    """(lat, lon) da payload APRS tipo !ddmm.mmN/dddmm.mmE (o = / @)."""
    m1 = _LAT.search(payload)
    m2 = _LON.search(payload)
    if not (m1 and m2):
        return None
    return _deg(m1.group(1), m1.group(2), m1.group(3)), _deg(m2.group(1), m2.group(2), m2.group(3))


def parse_direwolf_line(line: str):
    if ":" not in line or ">" not in line:
        return None
    m = re.search(r"([A-Z0-9\-]+)>[^:]+:(.*)$", line)
    if not m:
        return None
    call, payload = m.group(1), m.group(2)
    pos = parse_aprs_payload(payload)
    if not pos:
        return None
    return {"call": call, "lat": pos[0], "lon": pos[1], "comment": payload[:60]}


def from_direwolf(max_lines: int = 2000) -> list:
    try:
        text = process.DW_LOG.read_text(errors="replace")
    except OSError:
        return []
    out = {}
    for line in text.splitlines()[-max_lines:]:
        p = parse_direwolf_line(line)
        if p:
            out[p["call"]] = p
    return list(out.values())


def _kiss_frames(data: bytes) -> list:
    frames, buf, in_frame = [], bytearray(), False
    for b in data:
        if b == 0xC0:
            if in_frame and buf:
                frames.append(bytes(buf))
            buf, in_frame = bytearray(), True
        elif in_frame:
            buf.append(b)
    return frames


def _ax25_src_info(frame: bytes):
    if len(frame) < 16:
        return None
    f = frame[1:] if (frame[0] & 0x0F) == 0 else frame

    def call(seg):
        chars = "".join(chr(b >> 1) for b in seg[:6] if (b >> 1) != 0x20)
        ssid = (seg[6] >> 1) & 0x0F
        return f"{chars}-{ssid}" if ssid else chars

    src = call(f[7:14])
    info = f[16:]
    try:
        s = info.decode("latin-1", errors="replace")
    except Exception:  # noqa: BLE001
        s = ""
    return src, s


def from_kiss_tcp(host: str, port: int, wait: float = 2.5) -> list:
    out = {}
    data = b""
    try:
        with socket.create_connection((host, int(port)), timeout=wait) as s:
            s.settimeout(wait)
            try:
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except socket.timeout:
                pass
    except OSError:
        return []
    for fr in _kiss_frames(data):
        r = _ax25_src_info(fr)
        if not r:
            continue
        call, payload = r
        pos = parse_aprs_payload(payload)
        if pos:
            out[call] = {"call": call, "lat": pos[0], "lon": pos[1], "comment": payload[:60]}
    return list(out.values())


def snapshot(cfg: dict) -> list:
    """Posizioni da tutte le sorgenti configurate."""
    result = []
    for p in from_direwolf():
        p["source"] = "direwolf"
        result.append(p)
    for dev in (cfg.get("devices") or []):
        if dev.get("protocol") == "kiss-tcp" and dev.get("host") and dev.get("port"):
            for p in from_kiss_tcp(dev["host"], dev["port"]):
                p["source"] = dev.get("name", "lora")
                result.append(p)
    return result
