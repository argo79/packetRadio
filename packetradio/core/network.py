"""Rilevamento e scansione dispositivi di rete (LoRa APRS Guzman, ADS-B)."""
from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor

# porte note: 8001=KISS TCP (LoRa Guzman/Direwolf), 30005/30003=Beast/SBS (ADS-B),
# 7633=RNode WiFi (KISS TCP), 4242=Reticulum TCP (rnsd/transport)
SCAN_PORTS = (80, 8080, 8001, 30003, 30005, 7633, 4242)


def tcp_open(host: str, port, timeout: float = 1.0) -> bool:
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


def local_subnet() -> str | None:
    try:
        out = subprocess.run(["ip", "-o", "-4", "addr", "show"],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if " lo " in line or "127." in line:
            continue
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/(\d+)", line)
        if m:
            net = ipaddress.ip_network(f"{m.group(1)}/{m.group(2)}", strict=False)
            return str(net)
    return None


def http_title(host: str, port, timeout: float = 0.8) -> str:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall(f"GET / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
            data = s.recv(2048)
    except OSError:
        return ""
    txt = data.decode("latin-1", "replace")
    m = re.search(r"<title>([^<]+)</title>", txt, re.I)
    return (m.group(1).strip() if m else txt[:120]).replace("\n", " ")


def identify(open_ports) -> str:
    p = set(open_ports)
    if 8001 in p:
        return "lora-aprs"
    if 30003 in p or 30005 in p:
        return "adsb"
    if 7633 in p:
        return "rnode-wifi"
    if 4242 in p:
        return "reticulum-tcp"
    return "unknown"


def scan_host(host: str, timeout: float = 0.4) -> dict | None:
    op = [p for p in SCAN_PORTS if tcp_open(host, p, timeout=timeout)]
    if not op:
        return None
    return {"host": host, "ports": op, "type": identify(op),
            "web_port": 80 if 80 in op else (8080 if 8080 in op else None)}


def scan(subnet: str | None = None, max_hosts: int = 254, timeout: float = 0.4) -> list:
    subnet = subnet or local_subnet()
    if not subnet:
        return []
    try:
        net = ipaddress.ip_network(subnet, strict=False)
    except ValueError:
        return []
    hosts = [str(h) for h in net.hosts()][:max_hosts]
    res = []
    with ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(lambda h: scan_host(h, timeout=timeout), hosts):
            if r:
                res.append(r)
    return res


def find_rnode_wifi_ip(subnet: str | None = None, port: int = 7633,
                       timeout: float = 0.4) -> str | None:
    """Trova l'IP di un RNode in WiFi (KISS TCP 7633) sulla LAN corrente."""
    subnet = subnet or local_subnet()
    if not subnet:
        return None
    try:
        net = ipaddress.ip_network(subnet, strict=False)
    except ValueError:
        return None
    hosts = [str(h) for h in net.hosts()][:254]
    with ThreadPoolExecutor(max_workers=64) as ex:
        for h, ok in zip(hosts, ex.map(lambda x: tcp_open(x, port, timeout=timeout), hosts)):
            if ok:
                return h
    return None


def probe(dev: dict) -> dict:
    host = dev.get("host", "")
    ports = [p for p in (dev.get("port"), dev.get("web_port")) if p]
    res = {"name": dev.get("name", host), "type": dev.get("type", "?"),
           "host": host, "ping": ping(host), "ports": {}}
    for p in ports:
        res["ports"][int(p)] = tcp_open(host, int(p), timeout=1.2)
    res["ok"] = any(res["ports"].values())
    return res


def probe_all(cfg: dict) -> list:
    return [probe(d) for d in (cfg.get("devices") or [])]


def add_device(cfg: dict, name: str, dtype: str, host: str, port=None, web_port=None) -> list:
    dev = {"name": name, "type": dtype, "host": host}
    if port:
        dev["port"] = int(port)
    if web_port:
        dev["web_port"] = int(web_port)
    if dtype == "lora-aprs":
        dev.setdefault("protocol", "kiss-tcp")
        dev.setdefault("port", 8001)
        dev.setdefault("web_port", 80)
    elif dtype == "adsb":
        dev.setdefault("port", 30005)
        dev.setdefault("web_port", 8080)
    elif dtype == "rnode-wifi":
        dev.setdefault("port", 7633)
    elif dtype == "reticulum-tcp":
        dev.setdefault("port", 4242)
    devs = [d for d in (cfg.get("devices") or []) if d.get("name") != name]
    devs.append(dev)
    cfg["devices"] = devs
    return devs


def remove_device(cfg: dict, name: str) -> list:
    devs = [d for d in (cfg.get("devices") or []) if d.get("name") != name]
    cfg["devices"] = devs
    return devs

