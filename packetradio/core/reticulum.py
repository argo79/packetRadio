"""Contatti Reticulum (destination hash) salvati nel config unico."""
from __future__ import annotations

import re


def contacts(cfg: dict) -> list[dict]:
    r = cfg.setdefault("reticulum", {})
    return r.setdefault("contacts", [])


def add_contact(cfg: dict, name: str, destination: str) -> list[dict]:
    name = (name or "").strip()
    destination = (destination or "").strip()
    lst = [c for c in contacts(cfg) if c.get("name") != name]
    if name:
        lst.append({"name": name, "destination": destination})
    cfg["reticulum"]["contacts"] = lst
    return lst


def remove_contact(cfg: dict, name: str) -> list[dict]:
    lst = [c for c in contacts(cfg) if c.get("name") != name]
    cfg["reticulum"]["contacts"] = lst
    return lst


def find_contact(cfg: dict, name: str) -> dict | None:
    for c in contacts(cfg):
        if c.get("name") == name:
            return c
    return None


def resolve(cfg: dict, value: str) -> str:
    """Se ``value`` è il nome di un contatto ritorna il suo destination hash, altrimenti value."""
    c = find_contact(cfg, value)
    return (c or {}).get("destination") or value


def rnode_params(path=None) -> dict:
    """Parametri dell'interfaccia RNode letti da ``~/.reticulum/config`` (RNodeInterface).

    Ritorna ``{frequency, bandwidth, txpower, spreadingfactor, codingrate, port, enabled}``
    (stringhe) più ``found`` (bool). Se il file/sezione manca, ritorna i default noti.
    """
    from pathlib import Path
    p = Path(path) if path else (Path.home() / ".reticulum" / "config")
    defaults = {"frequency": "", "bandwidth": "", "txpower": "", "spreadingfactor": "",
                "codingrate": "", "port": "", "enabled": ""}
    out = {"found": False, **defaults}
    if not p.is_file():
        return out
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    cur_type = None
    keys = ("frequency", "bandwidth", "txpower", "spreadingfactor", "codingrate",
            "port", "enabled")
    for line in lines:
        m = re.match(r"\s*\[\[(.+?)\]\]", line)
        if m:
            cur_type = None
            continue
        m = re.match(r"\s*type\s*=\s*(\S+)", line)
        if m:
            cur_type = m.group(1)
            if cur_type == "RNodeInterface":
                out["found"] = True
            continue
        if cur_type != "RNodeInterface":
            continue
        m = re.match(r"\s*(\w+)\s*=\s*(.*?)\s*$", line)
        if m and m.group(1) in keys:
            out[m.group(1)] = m.group(2)
    return out


def _reticulum_cfg_path():
    from pathlib import Path
    return Path.home() / ".reticulum" / "config"


def _edit_reticulum(transform, dry_run: bool = False) -> dict:
    """Applica `transform(lines)` -> (nuove_righe, dettaglio) a ~/.reticulum/config (con .bak)."""
    path = _reticulum_cfg_path()
    if not path.is_file():
        return {"ok": False, "detail": f"{path} non trovato"}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)}
    new_lines, detail = transform(list(lines))
    if new_lines == lines:
        return {"ok": True, "changed": False, "detail": detail or "nessuna modifica"}
    if not dry_run:
        try:
            path.with_suffix(".bak").write_text("\n".join(lines) + "\n", encoding="utf-8")
            path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        except OSError as e:  # noqa: BLE001
            return {"ok": False, "detail": str(e)}
    return {"ok": True, "changed": True, "detail": detail}


def _insert_under_interfaces(lines: list, block: list) -> tuple[list, str]:
    """Inserisce `block` subito dopo la riga `[interfaces]` (o la crea)."""
    for i, ln in enumerate(lines):
        if ln.strip() == "[interfaces]":
            return lines[:i + 1] + block + lines[i + 1:], "ok"
    return lines + ["", "[interfaces]"] + block, "created"


def add_tcp_interface(cfg: dict | None = None, host: str = "", port: int = 4242,
                      name: str | None = None) -> dict:
    """Aggiunge un'interfaccia `TCPClientInterface` (host:port) in ~/.reticulum/config."""
    if not host:
        return {"ok": False, "detail": "host mancante"}
    label = name or f"packetRadio TCP {host}"

    def tf(lines):
        text = "\n".join(lines)
        if (f"target_host = {host}" in text) and (f"target_port = {int(port)}" in text):
            return lines, f"TCPClientInterface {host}:{int(port)} già presente"
        block = [f"  [[{label}]]", "    type = TCPClientInterface", "    enabled = yes",
                 f"    target_host = {host}", f"    target_port = {int(port)}",
                 "    kiss_framing = yes", ""]
        out, how = _insert_under_interfaces(lines, block)
        return out, (f"aggiunto TCPClientInterface {host}:{int(port)}"
                     if how == "ok" else f"creato [interfaces] + TCPClientInterface {host}:{int(port)}")

    return _edit_reticulum(tf)


def set_rnode_tcp(cfg: dict | None = None, host: str = "", port: int = 7633) -> dict:
    """Imposta l'`RNodeInterface` con `port = tcp://host[:port]` in ~/.reticulum/config."""
    if not host:
        return {"ok": False, "detail": "host mancante"}
    target = f"tcp://{host}" if int(port or 7633) == 7633 else f"tcp://{host}:{int(port)}"

    def tf(lines):
        out, cur_type, done = [], None, False
        for line in lines:
            m = re.match(r"\s*\[\[(.+?)\]\]", line)
            if m:
                cur_type = None
            else:
                m2 = re.match(r"\s*type\s*=\s*(\S+)", line)
                if m2:
                    cur_type = m2.group(1)
            if cur_type == "RNodeInterface" and not done:
                mp = re.match(r"(\s*port\s*=\s*)(\S+)(\s*)$", line)
                if mp:
                    line = f"{mp.group(1)}{target}{mp.group(3)}"
                    done = True
            out.append(line)
        if done:
            return out, f"RNodeInterface port = {target}"
        block = ["  [[RNode WiFi]]", "    type = RNodeInterface", "    enabled = yes",
                 f"    port = {target}", "    frequency = 869525000", "    bandwidth = 250000",
                 "    txpower = 14", "    spreadingfactor = 9", "    codingrate = 5", ""]
        out2, how = _insert_under_interfaces(lines, block)
        return out2, (f"aggiunto RNodeInterface {target}" if how == "ok"
                      else f"creato [interfaces] + RNodeInterface {target}")

    return _edit_reticulum(tf)


def sync_rnode_ip(cfg: dict | None = None, dry_run: bool = False) -> dict:
    """Aggiorna ``port = tcp://<ip>`` dell'RNodeInterface in ~/.reticulum/config con l'IP
    attuale dell'RNode WiFi (porta 7633). Evita il problema del DHCP che cambia IP."""
    import re as _re
    from pathlib import Path
    from . import network
    ip = network.find_rnode_wifi_ip()
    if not ip:
        return {"ok": False, "detail": "nessun RNode WiFi rilevato (porta 7633)"}
    path = Path.home() / ".reticulum" / "config"
    if not path.is_file():
        return {"ok": False, "detail": f"{path} non trovato"}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out, cur_type, old, changed = [], None, None, False
    for line in lines:
        m = _re.match(r"\s*\[\[(.+?)\]\]", line)
        if m:
            cur_type = None
        m = _re.match(r"\s*type\s*=\s*(\S+)", line)
        if m:
            cur_type = m.group(1)
        if cur_type == "RNodeInterface":
            mp = _re.match(r"(\s*port\s*=\s*)tcp://(\S+)(\s*)$", line)
            if mp:
                old = mp.group(2)
                if old != ip:
                    line = f"{mp.group(1)}tcp://{ip}{mp.group(3)}"
                    changed = True
        out.append(line)
    if old is None:
        return {"ok": False, "detail": "nessun 'port = tcp://…' in RNodeInterface"}
    if changed and not dry_run:
        try:
            path.with_suffix(".bak").write_text("\n".join(lines) + "\n", encoding="utf-8")
            path.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError as e:
            return {"ok": False, "detail": str(e)}
    return {"ok": True, "changed": changed, "old": old, "new": ip,
            "detail": (f"RNodeInterface port: {old} → {ip}" if changed
                       else f"RNodeInterface port già corretto ({ip})")}
