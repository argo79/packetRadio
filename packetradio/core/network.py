"""Rilevamento e scansione dispositivi di rete (LoRa APRS, ADS-B, SDR, KISS/AGWPE)."""
from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

# porte radio note:
#   8000=AGWPE (Direwolf/AGWPE), 8001=KISS TCP (Direwolf/LoRa Guzman), 7633=KISS RNode WiFi,
#   1234=SDR rtl_tcp, 5555=SDR spyserver, 30003/30005=ADS-B SBS/Beast,
#   4242=Reticulum TCP (rnsd/transport), 80/8080=web UI
SCAN_PORTS = (80, 8080, 8000, 8001, 1234, 5555, 7633, 4242, 30003, 30005)
SCAN_TTL = 15.0                     # cache scansione (secondi) per subnet
_SCAN_CACHE: dict = {"key": None, "t": 0.0, "data": []}

PORT_ROLES = {80: "web", 8080: "web", 8000: "AGWPE", 8001: "KISS", 1234: "SDR-rtl_tcp",
              5555: "SDR-spyserver", 30003: "ADS-B-SBS", 30005: "ADS-B-Beast",
              7633: "KISS-RNode", 4242: "Reticulum"}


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
    """Tipo del dispositivo dalle porte aperte (AGWPE/KISS/SDR/ADS-B/RNode/Reticulum)."""
    p = {int(x) for x in open_ports}
    if 8000 in p and 8001 in p:
        return "direwolf"          # TNC Direwolf: AGWPE 8000 + KISS 8001
    if 8001 in p:
        return "lora-aprs" if 80 in p else "kiss-tnc"   # Guzman (web 80) o KISS generico
    if 8000 in p:
        return "agwpe"
    if 30003 in p or 30005 in p:
        return "adsb"
    if 1234 in p:
        return "rtl-tcp"           # SDR in streaming (rtl_tcp)
    if 5555 in p:
        return "spyserver"         # SDR in streaming (Airspy SpyServer)
    if 7633 in p:
        return "rnode-wifi"
    if 4242 in p:
        return "reticulum-tcp"
    return "unknown"


def port_label(p) -> str:
    """Ruolo leggibile di una porta (web, AGWPE, KISS, SDR, ...)."""
    return PORT_ROLES.get(int(p), "?")


def scan_host(host: str, timeout: float = 0.4) -> dict | None:
    op = [p for p in SCAN_PORTS if tcp_open(host, p, timeout=timeout)]
    if not op:
        return None
    kind = identify(op)
    if kind == "unknown":          # niente rumore: solo interfacce radio riconosciute
        return None
    return {"host": host, "ports": op, "type": kind,
            "web_port": 80 if 80 in op else (8080 if 8080 in op else None)}


def scan(subnet: str | None = None, max_hosts: int = 254, timeout: float = 0.4,
         use_cache: bool = True) -> list:
    """Scansiona la subnet cercando dispositivi radio (KISS/AGWPE/SDR/ADS-B/RNode/Reticulum)."""
    subnet = subnet or local_subnet()
    if not subnet:
        return []
    try:
        net = ipaddress.ip_network(subnet, strict=False)
    except ValueError:
        return []
    key = (str(net), max_hosts)
    now = time.time()
    if use_cache and _SCAN_CACHE["key"] == key and (now - _SCAN_CACHE["t"]) < SCAN_TTL:
        return [dict(r) for r in _SCAN_CACHE["data"]]
    hosts = [str(h) for h in net.hosts()][:max_hosts]
    res = []
    with ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(lambda h: scan_host(h, timeout=timeout), hosts):
            if r:
                res.append(r)
    _SCAN_CACHE.update(key=key, t=time.time(), data=[dict(r) for r in res])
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
           "host": host, "ping": ping(host), "ports": {}, "web_port": dev.get("web_port")}
    for p in ports:
        res["ports"][int(p)] = tcp_open(host, int(p), timeout=1.2)
    res["ok"] = any(res["ports"].values())
    return res


def probe_all(cfg: dict) -> list:
    return [probe(d) for d in (cfg.get("devices") or [])]


def _ipkey(host: str):
    try:
        return (0, int(ipaddress.ip_address(host)))
    except ValueError:
        return (1, 0)


def net_all(cfg: dict, subnet: str | None = None) -> list:
    """Vista unica per **NET**: dispositivi *configurati* + *rilevati* (scan) uniti.

    Dedup per host: il dispositivo configurato vince per nome/tipo (`configured=True`),
    le porte aperte rilevate vengono aggiunte. Ordinati: configurati prima, poi per IP.
    """
    out: dict = {}
    for r in probe_all(cfg):
        host = str(r.get("host") or "").strip()
        if not host:
            continue
        out[host] = {
            "name": r.get("name") or host,
            "type": r.get("type") or "?",
            "host": host,
            "ping": bool(r.get("ping")),
            "ports": {int(k): bool(v) for k, v in (r.get("ports") or {}).items()},
            "web_port": r.get("web_port"),
            "configured": True,
        }
    for s in scan(subnet):
        host = str(s.get("host") or "").strip()
        if not host:
            continue
        openp = {int(p): True for p in (s.get("ports") or [])}
        cur = out.get(host)
        if cur is None:
            out[host] = {"name": host, "type": s.get("type") or "unknown", "host": host,
                         "ping": True, "ports": openp,
                         "web_port": s.get("web_port"), "configured": False}
        else:
            for p in openp:
                cur["ports"][p] = True          # lo scan l'ha visto aperto: prevale
            if cur["type"] in ("?", "", "unknown") and s.get("type"):
                cur["type"] = s["type"]
            if not cur.get("web_port") and s.get("web_port"):
                cur["web_port"] = s.get("web_port")
    return sorted(out.values(), key=lambda r: (not r["configured"], _ipkey(r["host"]),
                                               str(r["name"])))


def fmt_device(r: dict) -> str:
    """Riga NET: `IP  porta:ruolo …  [tipo]` (solo interfacce radio, niente asterischi)."""
    opens = [f"{p}:{port_label(p)}" for p, o in sorted((r.get("ports") or {}).items()) if o]
    return (f"{str(r.get('host', '')):<15} "
            f"{(' '.join(opens) or '-'):<34} "
            f"[{str(r.get('type', '?'))}]")


def fmt_net(res: list) -> str:
    """Testo multi-riga per NET (una riga per interfaccia radio trovata)."""
    return "\n".join(fmt_device(r) for r in (res or []))


def _svc(kind: str, name: str, host: str, port, web, configured: bool,
         ports=None) -> dict:
    return {"kind": kind, "name": name or host, "host": host, "port": port,
            "ports": list(ports or ([port] if port else [])),
            "web_port": web, "configured": bool(configured)}


def service_label(s: dict) -> str:
    """Riga leggibile di un servizio: ``TIPO nome host:porta`` (senza ripetere il tipo).

    Per ADS-B mostra **tutte le porte dati**: ``ADSB host (30003 SBS · 30005 Beast)``.
    """
    host = str(s.get("host") or "")
    name = str(s.get("name") or "")
    kind = str(s.get("kind") or "").upper()
    if not name or name == host or name.upper() == kind:
        base = host
    else:
        base = f"{name} {host}"
    if str(s.get("kind") or "") == "adsb":
        roles = {30003: "SBS", 30005: "Beast"}
        ps = sorted({int(p) for p in (s.get("ports") or []) if p})
        if len(ps) > 1 or (ps and ps[0] in roles):
            parts = [f"{p} {roles.get(p, '')}".strip() for p in ps]
            return f"{kind} {base} (" + " · ".join(parts) + ")"
    port = s.get("port")
    return f"{kind} {base}".strip() + (f":{port}" if port else "")


def services(cfg: dict, subnet: str | None = None) -> list:
    """Servizi radio trovati/**: una riga per servizio** (host con più servizi → più righe).

    Fonte: `net_all` (configurati + rilevati). Ritorna dict:
    ``{kind, name, host, port, web_port, configured}``.
    """
    rows = []
    for r in net_all(cfg, subnet):
        host = str(r.get("host") or "").strip()
        if not host:
            continue
        opens = {int(p) for p, v in (r.get("ports") or {}).items() if v}
        web = r.get("web_port") or (80 if 80 in opens else (8080 if 8080 in opens else None))
        name = r.get("name") or host
        cf = bool(r.get("configured"))
        kinds_host: set = set()
        # --- TNC (uno solo per host) ---
        if 8000 in opens and 8001 in opens:
            rows.append(_svc("direwolf", name, host, 8001, web, cf))
            kinds_host.update({"direwolf", "agwpe", "kiss-tnc"})
        elif 8001 in opens:
            kind = "lora-aprs" if 80 in opens else "kiss-tnc"
            rows.append(_svc(kind, name, host, 8001, web, cf))
            kinds_host.update({"lora-aprs", "kiss-tnc"})
        elif 8000 in opens:
            rows.append(_svc("agwpe", name, host, 8000, web, cf))
            kinds_host.add("agwpe")
        # --- servizi indipendenti (possono coesistere) ---
        for kind, ports in (("adsb", (30003, 30005)), ("rtl-tcp", (1234,)),
                            ("spyserver", (5555,)), ("rnode-wifi", (7633,)),
                            ("reticulum-tcp", (4242,))):
            hit = [p for p in ports if p in opens]
            if hit:
                rows.append(_svc(kind, name, host, hit[-1], web, cf,
                                 ports=sorted(hit) if kind == "adsb" else None))
                kinds_host.add(kind)
        # --- device configurato con tipo non ricavato dalle porte ---
        t = str(r.get("type") or "").lower()
        if t and t not in ("unknown", "?", "") and t not in kinds_host:
            p = None
            for pp in sorted(opens):
                if pp not in (80, 8080):
                    p = pp
                    break
            rows.append(_svc(t, name, host, p, web, cf))
    return rows


def register_adsb_feed(cfg: dict, host: str, port, web_port=None) -> dict:
    """Registra un feed ADS-B (host + porta dati 30003 SBS / 30005 Beast) come sorgente."""
    if not host:
        return {"ok": False, "detail": "host mancante"}
    a = cfg.setdefault("adsb", {})
    p = int(port) if port else 30005
    a["host"] = host
    a["port"] = p
    a["protocol"] = "sbs" if p == 30003 else "beast"
    if web_port:
        a["web_port"] = int(web_port)
    return {"ok": True, "detail": f"feed ADS-B: {host}:{p} ({a['protocol']})"}


def adsb_monitor_url(cfg: dict) -> str | None:
    """URL del monitor/mappa per il feed ADS-B registrato (web UI del device), o None."""
    a = cfg.get("adsb") or {}
    host = a.get("host")
    if not host:
        return None
    wp = a.get("web_port")
    return f"http://{host}:{wp}" if wp else None


def register_lora_kiss(cfg: dict, name: str, host: str, port=8001, web_port=None) -> dict:
    """Registra un device `lora-aprs` (KISS Guzman) così `aprs_ingest` lo usa come sorgente."""
    if not host:
        return {"ok": False, "detail": "host mancante"}
    nm = name or host
    add_device(cfg, nm, "lora-aprs", host, port=port or 8001, web_port=web_port)
    return {"ok": True, "detail": f"KISS APRS registrato: {nm} {host}:{int(port or 8001)}"}


def open_device_web(cfg: dict, dtype: str | None = None, name: str | None = None) -> dict:
    """Apre la web UI (web_port) di un device configurato (es. dtype='adsb')."""
    import webbrowser
    for d in (cfg.get("devices") or []):
        if name and d.get("name") != name:
            continue
        if dtype and str(d.get("type") or "").lower() != dtype.lower():
            continue
        host = d.get("host")
        if not host:
            continue
        wp = d.get("web_port") or d.get("port")
        url = f"http://{host}:{wp}" if wp else f"http://{host}"
        try:
            webbrowser.open(url)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)}
        return {"ok": True, "detail": f"{d.get('name') or host}: aperto {url}"}
    return {"ok": False, "detail": f"nessun device {dtype or ''} configurato".strip()}


def scan_rows(res: list) -> list:
    """Normalizza i risultati di `scan()` nello stesso formato di `net_all()`."""
    out = []
    for r in (res or []):
        host = str(r.get("host") or "")
        if not host:
            continue
        out.append({"name": host, "type": r.get("type") or "unknown", "host": host,
                    "ping": True, "ports": {int(p): True for p in (r.get("ports") or [])},
                    "configured": False})
    return out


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
    elif dtype in ("sdr", "rtl-tcp"):
        dev.setdefault("port", 1234)
        dev.setdefault("protocol", "rtl-tcp")
    elif dtype == "spyserver":
        dev.setdefault("port", 5555)
    elif dtype == "agwpe":
        dev.setdefault("port", 8000)
        dev.setdefault("protocol", "agwpe")
    elif dtype == "kiss-tnc":
        dev.setdefault("port", 8001)
        dev.setdefault("protocol", "kiss-tcp")
    elif dtype == "direwolf":
        dev.setdefault("port", 8000)
        dev.setdefault("web_port", 8001)      # KISS (stessa sonda: ping/porte)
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

