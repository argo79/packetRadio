"""Rilevamento dispositivi di rete (es. LoRa APRS Guzman: web UI + KISS TCP)."""
from __future__ import annotations

import socket
import subprocess


def tcp_open(host: str, port, timeout: float = 1.2) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def ping(host: str, timeout: int = 2) -> bool:
    try:
        p = subprocess.run(["ping", "-c", "1", "-W", str(timeout), host],
                           capture_output=True, timeout=timeout + 2)
        return p.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def probe(dev: dict) -> dict:
    host = dev.get("host", "")
    ports = [p for p in (dev.get("port"), dev.get("web_port")) if p]
    res = {"name": dev.get("name", host), "host": host, "ping": ping(host), "ports": {}}
    for p in ports:
        res["ports"][int(p)] = tcp_open(host, int(p))
    res["ok"] = any(res["ports"].values())
    return res


def probe_all(cfg: dict) -> list:
    return [probe(d) for d in (cfg.get("devices") or [])]
