"""Controllo di fldigi via XML-RPC: cambio modo e frequenza da GUI/TUI/CLI.

fldigi espone un server XML-RPC (default ``127.0.0.1:7362``, da abilitare in
fldigi → Configura → Misc → *XML-RPC server* / ``fldigi --xmlrpc-port 7362``).
Metodi usati: ``fldigi.get_mode`` / ``fldigi.set_mode`` /
``fldigi.get_frequency`` / ``fldigi.set_frequency``.
"""
from __future__ import annotations

import re
import xmlrpc.client

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7362

# modi piu' usati (fldigi accetta anche gli altri: PSK31, RTTY, CW, OLIVIA, ...)
COMMON_MODES = ["PSK31", "PSK63", "BPSK31", "QPSK31", "BPSK63", "QPSK63",
                "RTTY", "CW", "OLIVIA", "CONTESTIA", "MFSK32", "THOR22",
                "DOMINOEX", "HELL", "MT63", "FSQ"]


class _TimeoutTransport(xmlrpc.client.Transport):
    """Transport XML-RPC con timeout (il default di xmlrpc non ne ha)."""

    def __init__(self, timeout: float = 3.0, **kw):
        super().__init__(**kw)
        self._timeout = timeout

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn


def rpc_addr(cfg: dict) -> tuple[str, int]:
    """(host, porta) del server XML-RPC di fldigi dal profilo (`fldigi.rpc_*`)."""
    f = (cfg or {}).get("fldigi") or {}
    host = str(f.get("rpc_host") or DEFAULT_HOST).strip() or DEFAULT_HOST
    try:
        port = int(f.get("rpc_port") or DEFAULT_PORT)
    except (TypeError, ValueError):
        port = DEFAULT_PORT
    return host, port


def client(cfg: dict, timeout: float = 3.0) -> xmlrpc.client.ServerProxy:
    host, port = rpc_addr(cfg)
    return xmlrpc.client.ServerProxy(f"http://{host}:{port}/RPC2",
                                     transport=_TimeoutTransport(timeout=timeout),
                                     allow_none=True)


def _call(cfg: dict, method: str, *args, timeout: float = 3.0):
    return client(cfg, timeout).__getattr__(method)(*args)


def status(cfg: dict) -> dict:
    """Stato di fldigi: modo e frequenza correnti (Hz)."""
    try:
        mode = _call(cfg, "fldigi.get_mode")
        freq = _call(cfg, "fldigi.get_frequency")
    except Exception as e:  # noqa: BLE001  (Fault, OSError, ProtocolError, ...)
        host, port = rpc_addr(cfg)
        return {"ok": False, "mode": "", "freq": 0,
                "detail": f"XML-RPC {host}:{port} non raggiungibile ({e}) — "
                          "abilita in fldigi → Configura → Misc → XML-RPC server"}
    return {"ok": True, "mode": str(mode), "freq": int(freq),
            "detail": f"modo={mode}  freq={format_freq(int(freq))}"}


def set_mode(cfg: dict, mode: str) -> dict:
    """Cambia il modo di fldigi (es. ``PSK31``)."""
    mode = (mode or "").strip().upper()
    if not mode:
        return {"ok": False, "detail": "modo mancante"}
    try:
        _call(cfg, "fldigi.set_mode", mode)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"set_mode {mode} fallito: {e}"}
    return {"ok": True, "detail": f"modo {mode} impostato"}


def set_freq(cfg: dict, hz: int) -> dict:
    """Imposta la frequenza (Hz) di fldigi."""
    try:
        hz = int(hz)
    except (TypeError, ValueError):
        return {"ok": False, "detail": f"frequenza non valida: {hz!r}"}
    if hz <= 0:
        return {"ok": False, "detail": "frequenza mancante"}
    try:
        _call(cfg, "fldigi.set_frequency", hz)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"set_frequency fallito: {e}"}
    return {"ok": True, "detail": f"frequenza {format_freq(hz)}"}


def parse_freq(text: str):
    """Hz da testo libero: ``14074000`` (Hz), ``7.074M`` / ``7.074 MHz``, ``7074k``, ``14.074`` (MHz)."""
    s = (text or "").strip().lower().replace(",", ".")
    if not s:
        return None
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*(g|ghz|m|mhz|k|khz)?$", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2) or ""
    if unit in ("g", "ghz"):
        val *= 1e9
    elif unit in ("m", "mhz"):
        val *= 1e6
    elif unit in ("k", "khz"):
        val *= 1e3
    elif "." in m.group(1):
        val *= 1e6          # senza unita' ma con decimali -> MHz (es. 7.074)
    hz = int(round(val))
    return hz if hz > 0 else None


def format_freq(hz: int) -> str:
    """Hz -> ``7.0740 MHz`` (formato leggibile)."""
    try:
        return f"{int(hz) / 1e6:.4f} MHz"
    except (TypeError, ValueError):
        return str(hz)
