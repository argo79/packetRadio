"""Registro dei tool con modalità (es. Direwolf APRS 1200 / packet 2400)."""
from __future__ import annotations

from . import process

# modalità di Direwolf
DIREWOLF_MODES = {
    "aprs": "APRS 1200 (iGate)",
    "2400": "Packet 2400 (QPSK, no APRS)",
    "tnc1200": "TNC 1200 (KISS puro, no APRS)",
    "tnc2400": "TNC 2400 (KISS puro, QPSK, per tncattach)",
}

TOOLS = [
    {"key": "direwolf", "label": "Direwolf (TNC audio)",
     "desc": "TNC software: AGWPE 8000 + KISS 8001", "modes": list(DIREWOLF_MODES)},
    {"key": "pat", "label": "Pat (Winlink)", "desc": "web UI http://localhost:8080"},
    {"key": "rnsd", "label": "Reticulum (rnsd)", "desc": "rete Reticulum"},
    {"key": "yaac", "label": "YAAC (APRS client)", "desc": "client APRS GUI"},
]


def start(tool: str, cfg: dict, mode: str | None = None) -> str:
    if tool == "direwolf":
        return process.start_direwolf(cfg, mode)
    return process.start(tool, cfg)


def label(tool: str, mode: str | None = None) -> str:
    if tool == "direwolf" and mode in DIREWOLF_MODES:
        return f"Direwolf — {DIREWOLF_MODES[mode]}"
    for t in TOOLS:
        if t["key"] == tool:
            return t["label"]
    return tool
