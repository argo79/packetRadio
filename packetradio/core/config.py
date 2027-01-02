"""Configurazione centralizzata di packetRadio Control.

Un unico profilo JSON (~/.config/packetradio/config.json) da cui il generatore
ricava tutti i file personali (direwolf.conf, packetnet.conf, pat, reticulum).
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

APP = "packetradio"


def _xdg(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or default).expanduser()


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", "~/.config") / APP
STATE_DIR = _xdg("XDG_STATE_HOME", "~/.local/state") / APP
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULTS: dict = {
    "version": 1,
    "identity": {
        "callsign": "N0CALL",
        "ssid": 0,
        "locator": "",
        "lat": "",
        "lon": "",
        "aprs_passcode": "",
        "callsign_aprs": "",
    },
    "audio": {
        "device": "plughw:1,0",
        "channels": 1,
        "modem": 1200,
        "ptt": "CM108",
        "ptt_hid": "",
    },
    "transport": {
        "mode": "direwolf",  # direwolf | serial-tnc | rnode | heltec
        "serial_port": "/dev/ttyACM0",
        "serial_baud": 115200,
        "rnode_host": "",
        "rnode_port": 7633,
    },
    "aprs": {
        "enabled": True,
        "igserver": "euro.aprs2.net",
        "beacon_rf": False,
        "digipeat": False,
        "lat": "00^00.00N",
        "lon": "000^00.00E",
        "comment": "iGate",
    },
    "packet_ip": {
        "enabled": False,
        "ssid": 12,
        "ip": "44.0.0.1",
        "subnet": "44.0.0.0/28",
        "freq_mhz": "144.300",
        "baud": "auto",
        "peer_ip": "",
        "peer_callsign": "",
        "kiss_mode": "tcp",
        "kiss_host": "127.0.0.1",
        "kiss_port": 8001,
        "txdelay": 300,
        "txtail": 30,
        "persist": 128,
        "slottime": 100,
        "filter_multicast": 1,
    },
    "winlink": {
        "enabled": True,
        "engine": "agwpe",
        "agwpe_addr": "localhost:8000",
        "password": "",
        "listen_ax25": True,
        "ssid": 0,
        "gateway": "",
        "alias": "telnet",
    },
    "fldigi": {
        "rpc_host": "127.0.0.1",
        "rpc_port": 7362,
        "mode": "PSK31",
        "freq": "",
    },
    "reticulum": {
        "enabled": False,
        "kiss_speed": 1200,
        "contacts": [],
    },
    "sdr": {"tcp_host": "", "tcp_port": 1234},
    "adsb": {"host": "", "port": 30005, "protocol": "beast", "web_port": ""},
    "rnode": {
        "mode": "",
        "bt_pin": "123456",
        "wifi_mode": "OFF",
        "wifi_ssid": "",
        "wifi_psk": "",
        "tnc_freq": "",
        "tnc_bw": "",
        "tnc_txp": "",
        "tnc_sf": "",
        "tnc_cr": "",
    },
    "ui": {"theme": "cyber", "lang": "it"},
    "tools": {"autostart": ["direwolf"]},
    "profiles": {
        "aprs": ["direwolf:aprs"],
        "packet2400": ["direwolf:2400"],
        "winlink": ["direwolf:aprs", "pat"],
        "rns": ["direwolf:aprs", "rnsd"],
        "packet": ["direwolf:2400", "ax25"],
    },
    "devices": [
        {"name": "LoRa APRS", "type": "lora-aprs", "host": "192.168.1.186",
         "protocol": "kiss-tcp", "port": 8001, "web_port": 80},
    ],
    "interfaces": {"audio": True, "rnode": True, "gps": True, "sdr": True},
    "net_active": [],
    "iface_sel": {"audio": 0, "sdr": 0, "rnode": 0, "gps": 0},
    "map_port": 8088,
    "map_auto_seconds": 30,
    # mappa offline: cartella mappe (default `maps/` nel progetto, fuori da git),
    # layer espliciti (se vuoto -> auto-scan della cartella), fallback online e TopoMap.
    "map_maps_dir": "maps",
    "map_layers": [],
    "map_default_layer": "",
    "map_online_fallback": True,
    "map_topomap": False,
}


def deep_merge(base: dict, override: dict) -> dict:
    """Fonde ``override`` dentro ``base`` (ricorsivo sui dict, liste sostituite)."""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return copy.deepcopy(override)
    out = copy.deepcopy(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: Path | None = None) -> dict:
    p = Path(path) if path else CONFIG_PATH
    data: dict = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            data = {}
    return deep_merge(DEFAULTS, data)


def save_config(cfg: dict, path: Path | None = None) -> Path:
    p = Path(path) if path else CONFIG_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".config-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    os.chmod(tmp, 0o600)  # contiene password Winlink / passcode APRS
    os.replace(tmp, p)
    return p


def get(cfg: dict, dotted: str, default=None):
    cur = cfg
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return cur


def set_value(cfg: dict, dotted: str, value):
    parts = dotted.split(".")
    cur = cfg
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    cur[parts[-1]] = value
    return cfg


def call_with_ssid(callsign: str, ssid) -> str:
    """'N0CALL' + ssid 0 -> 'N0CALL'; ssid 12 -> 'N0CALL-12'."""
    callsign = (callsign or "").strip().upper()
    try:
        ssid_i = int(ssid)
    except (TypeError, ValueError):
        ssid_i = 0
    if not callsign:
        return "N0CALL"
    return callsign if ssid_i == 0 else f"{callsign}-{ssid_i}"
