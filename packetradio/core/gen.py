"""Generatori: dal profilo centralizzato ai file di configurazione personali."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import call_with_ssid

PAT_SCHEMA = {
    "version_reporting_disabled": False,
    "auxiliary_addresses": [],
    "auto_download_size_limit": -1,
    "service_codes": ["PUBLIC", "MERCURY", "DATA2G", "MODEM73", "AETHER", "IONHF", "VARDEFM"],
    "http_addr": "localhost:8080",
    "motd": ["Open source Winlink client - getpat.io"],
    "connect_aliases": {"telnet": "telnet://{mycall}:CMSTelnet@cms.winlink.org:8772/wl2k"},
    "hamlib_rigs": {},
    "ax25": {"engine": "agwpe", "rig": "", "beacon": {"every": 3600, "message": "Winlink P2P", "destination": "IDENT"}},
    "ax25_linux": {"port": "wl2k"},
    "agwpe": {"addr": "localhost:8000", "radio_port": 0},
    "serial-tnc": {"path": "/dev/ttyACM0", "serial_baud": 115200, "hbaud": 1200, "type": "kenwood"},
    "ardop": {"addr": "localhost:8515", "arq_bandwidth": {"Forced": False, "Max": 500}, "connect_requests": 10,
              "rig": "", "ptt_ctrl": False, "beacon_interval": 0, "cwid_enabled": True},
    "pactor": {"engine": "serial", "path": "/dev/ttyUSB0", "baudrate": 57600, "rig": "", "custom_init_script": ""},
    "pactor_ptb": {"addr": "localhost:8300"},
    "telnet": {"listen_addr": ":8774", "password": ""},
    "varahf": {"addr": "localhost:8300", "bandwidth": 2300, "rig": "", "ptt_ctrl": False},
    "varafm": {"addr": "localhost:8300", "rig": "", "ptt_ctrl": False},
    "gpsd": {"enable_http": False, "allow_forms": False, "use_server_time": False,
             "update_locator": False, "addr": "localhost:2947"},
    "schedule": {},
}


def repo_root() -> Path:
    env = os.environ.get("PACKETRADIO_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2]


def home() -> Path:
    return Path.home()


def _write_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    path.write_text(text, encoding="utf-8")
    return True


def _ptt(audio: dict) -> str:
    ptt = audio.get("ptt") or "CM108"
    if audio.get("ptt_hid"):
        ptt = f"{ptt} {audio['ptt_hid']}"
    return ptt


def render_direwolf(cfg: dict) -> str:
    i, a, ap = cfg["identity"], cfg["audio"], cfg["aprs"]
    mycall_aprs = i.get("callsign_aprs") or call_with_ssid(i.get("callsign"), i.get("ssid"))
    out = [
        "# direwolf.conf — generato da packetRadio Control",
        f"# nominativo: {mycall_aprs}",
        f"ADEVICE  {a['device']}",
        f"ACHANNELS {a['channels']}",
        "CHANNEL 0",
        f"MYCALL  {mycall_aprs}",
        f"MODEM {a['modem']}",
        f"PTT  {_ptt(a)}",
        "KISSPORT  8001",
        "AGWPORT   8000",
    ]
    if ap.get("enabled"):
        out += [
            f"IGSERVER  {ap['igserver']}",
            f"IGLOGIN   {i['callsign']} {i.get('aprs_passcode','')}",
            "IGTXLIMIT 6 10",
            'PBEACON sendto=IG delay=0:30 every=60:00 symbol="igate" overlay=R '
            f'lat={ap["lat"]} long={ap["lon"]} comment="{i["callsign"]} {ap["comment"]}"',
        ]
        if ap.get("beacon_rf"):
            out.append('PBEACON delay=1 every=30 overlay=R symbol="igate" '
                       f'lat={ap["lat"]} long={ap["lon"]} comment="{i["callsign"]} {ap["comment"]}"')
    return "\n".join(out) + "\n"


def render_direwolf_packet2400(cfg: dict) -> str:
    i, a, p = cfg["identity"], cfg["audio"], cfg["packet_ip"]
    node_call = call_with_ssid(i.get("callsign"), p.get("ssid"))
    return "\n".join([
        "# direwolf-packet-2400.conf — generato da packetRadio Control",
        "# SOLO packet 2400 (QPSK), niente APRS/iGate",
        f"ADEVICE  {a['device']}",
        f"ACHANNELS {a['channels']}",
        "CHANNEL 0",
        f"MYCALL  {node_call}",
        "MODEM 2400",
        f"PTT  {_ptt(a)}",
        "KISSPORT  8001",
        "AGWPORT   8000",
    ]) + "\n"


def render_packetnet(cfg: dict) -> str:
    i, p, t = cfg["identity"], cfg["packet_ip"], cfg["transport"]
    kiss_mode = "serial" if t.get("mode") == "serial-tnc" else p.get("kiss_mode", "tcp")
    lines = [
        "# packetnet.conf — generato da packetRadio Control",
        f'CALLSIGN="{i["callsign"]}"',
        f'SSID="{p["ssid"]}"',
        f'FREQ_MHZ="{p["freq_mhz"]}"',
        f'BAUD="{p["baud"]}"',
        f'NODE_IP="{p["ip"]}"',
        f'SUBNET="{p["subnet"]}"',
        f'PEER_IP="{p.get("peer_ip","")}"',
        f'PEER_CALLSIGN="{p.get("peer_callsign","")}"',
        f'TXDELAY="{p["txdelay"]}"',
        f'TXTAIL="{p["txtail"]}"',
        f'PERSIST="{p["persist"]}"',
        f'SLOTTIME="{p["slottime"]}"',
        f'FILTER_MULTICAST="{p["filter_multicast"]}"',
        'AXPORT="ax0"',
        'PACLEN="256"',
        'WINDOW="4"',
        f'KISS_HOST="{p["kiss_host"]}"',
        f'KISS_PORT="{p["kiss_port"]}"',
        'SOCAT_PTY="/tmp/kiss-ax25"',
        f'KISS_MODE="{kiss_mode}"',
        f'KISS_SERIAL="{t["serial_port"]}"',
        f'KISS_BAUD="{t["serial_baud"]}"',
    ]
    return "\n".join(lines) + "\n"


def render_pat(cfg: dict, existing: dict | None = None) -> dict:
    i, w = cfg["identity"], cfg["winlink"]
    pat = json.loads(json.dumps(PAT_SCHEMA))  # copia profonda
    if isinstance(existing, dict):
        pat.update(existing)  # preserva campi non gestiti (es. connect_aliases)
    pat["mycall"] = i["callsign"]
    pat["locator"] = i.get("locator", "")
    if w.get("password"):
        pat["secure_login_password"] = w["password"]
    pat.setdefault("ax25", {})["engine"] = w.get("engine", "agwpe")
    pat.setdefault("agwpe", {})["addr"] = w.get("agwpe_addr", "localhost:8000")
    pat["listen"] = ["ax25"] if w.get("listen_ax25", True) else []
    return pat


def render_reticulum(cfg: dict) -> str:
    i, r = cfg["identity"], cfg["reticulum"]
    enabled = "yes" if r.get("enabled") else "no"
    return "\n".join([
        "",
        "  # Reticulum su packet radio via Direwolf (generato da packetRadio Control)",
        "  # Aggiungi sotto [interfaces] in ~/.reticulum/config",
        "  [[Digirig via Direwolf]]",
        "    type = AX25KISSInterface",
        f"    enabled = {enabled}",
        f"    callsign = {i['callsign']}",
        f"    ssid = {i.get('ssid', 0)}",
        "    port = /tmp/kiss-direwolf",
        f"    speed = {r.get('kiss_speed', 1200)}",
        "    databits = 8",
        "    parity = none",
        "    stopbits = 1",
        "    flow_control = false",
        "    preamble = 150",
        "    txtail = 10",
        "    persistence = 200",
        "    slottime = 20",
    ]) + "\n"


def targets(cfg: dict) -> dict:
    """Mappa logica -> percorso del file personale."""
    root, h = repo_root(), home()
    return {
        "direwolf": h / "direwolf.conf",
        "direwolf2400": root / "configs" / "direwolf-packet-2400.conf",
        "packetnet": root / "configs" / "packetnet.conf",
        "pat": h / ".config" / "pat" / "config.json",
        "reticulum": root / "configs" / "reticulum-kiss-interface.txt",
    }


def generate_all(cfg: dict) -> list[tuple[Path, bool]]:
    """Rigenera tutti i file personali dal profilo. Ritorna [(path, cambiato)]."""
    t = targets(cfg)
    result: list[tuple[Path, bool]] = [
        (t["direwolf"], _write_if_changed(t["direwolf"], render_direwolf(cfg))),
        (t["direwolf2400"], _write_if_changed(t["direwolf2400"], render_direwolf_packet2400(cfg))),
        (t["packetnet"], _write_if_changed(t["packetnet"], render_packetnet(cfg))),
    ]
    existing = None
    if t["pat"].is_file():
        try:
            existing = json.loads(t["pat"].read_text(encoding="utf-8"))
        except (ValueError, OSError):
            existing = None
    pat_text = json.dumps(render_pat(cfg, existing), indent=2) + "\n"
    changed = _write_if_changed(t["pat"], pat_text)
    try:
        os.chmod(t["pat"], 0o600)
    except OSError:
        pass
    result.append((t["pat"], changed))
    result.append((t["reticulum"], _write_if_changed(t["reticulum"], render_reticulum(cfg))))
    return result
