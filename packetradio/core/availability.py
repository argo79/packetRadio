"""Motore di disponibilità: cosa è presente, cosa è attivo, cosa è escluso.

Ordine logico: RILEVA (hardware) -> GESTISCI (avvia/ferma) -> USA (app/servizi).
"""
from __future__ import annotations

import re
import shutil


_HW_CACHE = {"t": 0.0, "v": None}

# VID/PID dei dongle SDR USB noti (RTL-SDR, Airspy, HackRF, SDRplay, Lime, Pluto, bladeRF)
_SDR_VIDS = ("0bda:283", "1d50:60a1", "1d50:6089", "1d50:604b", "1d50:6066",
             "1d50:6108", "1df7:30", "0456:b673")
# tipi di device configurati che sono SDR **esterni / via IP**
SDR_NET_TYPES = ("sdr", "adsb", "rtl-tcp", "spyserver")


def sdr_net_devices(cfg: dict) -> list:
    """Device SDR esterni/IP configurati (tipo ``sdr|adsb|rtl-tcp|spyserver``)."""
    out = []
    for d in ((cfg or {}).get("devices") or []):
        if str(d.get("type") or "").lower() in SDR_NET_TYPES and d.get("host"):
            out.append(d)
    return out


def iface_on(cfg: dict, kind: str) -> bool:
    """True se l'interfaccia è attivata (`interfaces.<kind>` nel profilo)."""
    ic = cfg.get("interfaces", {}) if isinstance(cfg, dict) else {}
    v = ic.get(kind) if isinstance(ic, dict) else None
    if isinstance(v, bool):
        return v
    if isinstance(v, list):
        if not v:
            return True
        return any((bool(x.get("active", True)) if isinstance(x, dict) else bool(x)) for x in v)
    return True


def set_iface(cfg: dict, kind: str, active: bool) -> bool:
    """Attiva/disattiva un'interfaccia (audio|rnode|gps|sdr) nel profilo."""
    if kind not in ("audio", "rnode", "gps", "sdr"):
        return False
    ic = cfg.setdefault("interfaces", {})
    if not isinstance(ic, dict):
        ic = {}
        cfg["interfaces"] = ic
    ic[kind] = bool(active)
    return True


def hw_cached(ttl: float = 30.0) -> dict:
    """Come hw() ma con cache (evita udevadm a ogni refresh)."""
    import time
    now = time.time()
    if _HW_CACHE["v"] is None or now - _HW_CACHE["t"] > ttl:
        _HW_CACHE["v"] = hw()
        _HW_CACHE["t"] = now
    return _HW_CACHE["v"]


def mark(available: bool, active: bool) -> str:
    """Pallino a 3 stati: attivo ● / disponibile ○ / assente –."""
    return "●" if active else ("○" if available else "–")


def _which(name: str):
    e = shutil.which(name)
    if e:
        return e
    from pathlib import Path
    p = Path.home() / ".local" / "bin" / name
    return str(p) if p.is_file() else None


def hw() -> dict:
    """Rileva la presenza hardware: audio, rnode, gps, sdr."""
    from . import gps as _gps, hardware, rnode as _rnode
    audio = False
    try:
        audio = bool(hardware.cm108_devices())      # interfaccia radio = Digirig/CM108 (PTT)
    except Exception:  # noqa: BLE001
        audio = False
    rnode = False
    try:
        rnode = bool(_rnode.find_port())
    except Exception:  # noqa: BLE001
        rnode = False
    gps = False
    try:
        gps = bool(_gps.gps_tty()) or bool(_gps.gpsd_running().get("pids"))
    except Exception:  # noqa: BLE001
        gps = False
    sdr = False
    try:
        sdr = bool(_sdr_entries())           # dongle USB collegati
    except Exception:  # noqa: BLE001
        sdr = False
    if not sdr:
        sdr = bool(_which("rtl_433") or _which("rtl_sdr") or _which("gqrx"))
    return {"audio": audio, "rnode": rnode, "gps": gps, "sdr": sdr}


def actions(cfg: dict, st: dict | None = None) -> dict:
    """Stato per azione/pulsante: {available, active, reason}.

    Regole:
      - scheda audio: Direwolf (aprs/tnc1200/2400) e le app soundcard (fldigi…) si escludono;
      - SDR: rtl_433/dump1090/gqrx si escludono (un solo dongle);
      - RNode: normal/tnc si escludono;
      - Pat/AX25/tncattach richiedono Direwolf attivo (AGWPE/KISS).
    """
    from . import process as P, sdr as _sdr, status as S
    st = st or S.collect(cfg)
    h = hw()
    dw = st["direwolf"]["running"]
    pat_run = bool(st["pat"]["running"])
    rnsd_run = bool(st["rnsd"]["running"])
    yaac_run = bool(st["yaac"]["running"])
    gpsd_run = bool(st["gpsd"]["running"])
    ax25_on = bool(st["ax25"]["present"])
    tnc_on = bool(st["tncattach"]["present"])
    sc_app = None
    for name in ("fldigi", "js8call", "wsjtx", "freedv", "qsstv", "flmsg"):
        if _running_x(name):
            sc_app = name
            break
    sdr_app = _sdr.sdr_user()
    res: dict = {}

    def put(k, avail, reason="", active=False):
        st = "active" if active else ("ready" if avail else "absent")
        res[k] = {"available": bool(avail), "active": bool(active), "state": st,
                  "reason": "" if avail else reason}

    # --- Direwolf (scheda audio) ---
    for mode in ("dw_aprs", "dw_tnc1200", "dw_2400", "dw_tnc2400"):
        if not h["audio"]:
            put(mode, False, "nessuna scheda audio")
        elif sc_app:
            put(mode, False, f"scheda audio occupata da {sc_app}")
        else:
            put(mode, True, active=dw)
    # --- app soundcard (fldigi, js8call, ...) ---
    for key in ("fldigi", "flmsg", "js8call", "wsjtx", "freedv", "qsstv"):
        if not h["audio"]:
            put(key, False, "nessuna scheda audio")
        elif dw:
            put(key, False, "Direwolf usa la scheda audio")
        else:
            put(key, True, active=_running_x({"flmsg": "flmsg"}.get(key, key)))
    # --- SDR ---
    sdr_remote = bool((cfg.get("sdr") or {}).get("tcp_host"))
    for key, app in (("rtl433", "rtl_433"), ("dump1090", "dump1090"), ("gqrx", "gqrx")):
        if not (h["sdr"] or sdr_remote):
            put(key, False, "nessun SDR (dongle USB o SDR via IP)")
        elif sdr_app and sdr_app != app:
            put(key, False, f"SDR occupato da {sdr_app}")
        else:
            put(key, True, active=(sdr_app == app))
    # --- ADS-B: feed online registrato OPPURE SDR locale attiva ---
    adsb_feed = bool((cfg.get("adsb") or {}).get("host"))
    sdr_on = iface_on(cfg, "sdr")
    put("adsb", adsb_feed or sdr_on,
        "nessun feed ADS-B online e SDR locale non attiva")
    put("adsb_local", sdr_on and bool(h["sdr"]),
        "serve SDR attiva e un dongle SDR locale")
    # --- RNode: modalità MUTUAMENTE ESCLUSIVE (TNC/NORMAL/WIFI/BT) ---
    rmode = str((cfg.get("rnode") or {}).get("mode") or "").lower()
    for key, name in (("rnode_tnc", "tnc"), ("rnode_normal", "normal"),
                      ("rnode_wifi", "wifi"), ("rnode_bt", "bt")):
        if not h["rnode"]:
            put(key, False, "nessun RNode")
        elif rmode and rmode != name:
            put(key, False, f"RNode in modalità {rmode}: fai OFF")
        else:
            put(key, True, active=(rmode == name))
    # --- servizi ---
    put("pat", dw, "richiede Direwolf attivo (AGWPE)", active=pat_run)
    put("pat_connect", dw, "richiede Direwolf attivo (AGWPE)")
    put("winlink_ics213", dw, "richiede Direwolf attivo (AGWPE)")
    put("ax25", dw, "richiede Direwolf attivo (KISS)", active=ax25_on)
    put("tncattach", dw, "richiede Direwolf attivo (KISS)", active=tnc_on)
    put("rnsd", dw or h["rnode"], "serve KISS (Direwolf/RNode)", active=rnsd_run)
    put("rnsd_apps", rnsd_run, "richiede rnsd attivo")
    put("gpsd", h["gps"], "nessun GPS", active=gpsd_run)
    put("gps_status", h["gps"], "nessun GPS")            # controllo (mai verde)
    put("gps_cgps", gpsd_run, "gpsd non attivo")         # controllo (mai verde)
    put("pat_web", pat_run, "Pat non attivo")            # apri web UI di Pat (8080)
    put("yaac", True, active=yaac_run)
    # --- STOP / DOWN: cliccabili solo se il servizio e' attivo (ma NON verdi:
    #     il verde "attivo" resta sul pulsante di avvio, uno solo per servizio) ---
    put("dw_stop", dw, "Direwolf non attivo")
    put("pat_stop", pat_run, "Pat non attivo")
    put("rnsd_stop", rnsd_run, "rnsd non attivo")
    put("yaac_stop", yaac_run, "YAAC non attivo")
    put("ax25_down", ax25_on, "ax0 non attivo")
    put("tncattach_down", tnc_on, "tnc0 non attivo")
    put("rtl433_stop", sdr_app == "rtl_433", "rtl_433 non attivo")
    put("dump1090_stop", sdr_app == "dump1090", "dump1090 non attivo")
    put("gpsd_stop", gpsd_run, "gpsd non attivo")
    # --- controlli che richiedono il tool attivo ---
    put("fldigi_ctl", _running_x("fldigi"), "fldigi non attivo")
    put("rnode_info", h["rnode"], "nessun RNode")
    put("rnode_wifi_off", h["rnode"], "nessun RNode")
    # PTT TEST pilota il PTT (CM108/rigctl) e TONE suona sulla scheda: servono solo
    # la scheda/PTT presenti (restano cliccabili anche con Direwolf attivo)
    put("ptt_test", h["audio"], "serve PTT/scheda audio (CM108)")
    put("tone_test", h["audio"], "serve scheda audio (CM108)")
    put("ptt_off", True)
    # sotto-tool APRS: sbloccati quando Direwolf e' attivo (APRS 1200)
    ap = cfg.get("aprs", {})
    for k, flag in (("igate", ap.get("enabled")), ("beacon_rf", ap.get("beacon_rf")),
                    ("digipeat", ap.get("digipeat"))):
        put(k, dw, "richiede Direwolf attivo", active=bool(dw and flag))
    # --- gating di ATTIVAZIONE: interfaccia spenta -> tool dipendenti grigi ---
    deps = {
        "audio": ("dw_aprs", "dw_tnc1200", "dw_2400", "dw_tnc2400", "fldigi", "flmsg",
                  "js8call", "wsjtx", "freedv", "qsstv", "ptt_test", "tone_test"),
        "sdr": ("rtl433", "dump1090", "gqrx", "rtl433_stop", "dump1090_stop"),
        "rnode": ("rnode_normal", "rnode_tnc", "rnode_wifi", "rnode_bt", "rnode_info",
                  "rnode_wifi_off"),
        "gps": ("gpsd", "gpsd_stop", "gps_status", "gps_cgps"),
    }
    for kind, keys in deps.items():
        if iface_on(cfg, kind):
            continue
        for k in keys:
            if k in res:
                put(k, False, f"interfaccia {kind} non attivata (premi ATTIVA)")
    return res


# Pulsante (id TUI) -> chiave di `actions()`. Unica tabella condivisa TUI/GUI.
BUTTON_ACTIONS: dict = {
    # Direwolf
    "dw-aprs": "dw_aprs", "dw-tnc1200": "dw_tnc1200", "dw-2400": "dw_2400",
    "dw-tnc2400": "dw_tnc2400",
    "stop-direwolf": "dw_stop",
    # Winlink / Pat
    "start-pat": "pat", "stop-pat": "pat_stop",
    "winlink-ics213": "winlink_ics213", "winlink-connect": "pat_connect",
    "pat-web": "pat_web",
    # Reticulum
    "start-rnsd": "rnsd", "stop-rnsd": "rnsd_stop", "rns-status": "rnsd",
    "app-nomadnet": "rnsd_apps", "app-rnx": "rnsd_apps",
    "app-rnsh": "rnsd_apps", "app-rncp": "rnsd_apps",
    # APRS client / packet IP
    "aprs-igate": "igate", "aprs-beacon": "beacon_rf", "aprs-digipeat": "digipeat",
    "start-yaac": "yaac", "stop-yaac": "yaac_stop",
    "ax25-up": "ax25", "ax25-down": "ax25_down",
    "tc-up": "tncattach", "tc-down": "tncattach_down",
    # modi digitali (scheda audio condivisa)
    "app-fldigi": "fldigi", "app-flmsg": "flmsg", "app-js8call": "js8call",
    "app-wsjtx": "wsjtx", "app-freedv": "freedv", "app-qsstv": "qsstv",
    "fldigi-mode": "fldigi_ctl", "fldigi-freq": "fldigi_ctl", "fldigi-status": "fldigi_ctl",
    # SDR
    "app-gqrx": "gqrx", "rtl433-start": "rtl433", "rtl433-stop": "rtl433_stop",
    "dump1090-start": "dump1090", "dump1090-stop": "dump1090_stop",
    "adsb-open": "adsb", "adsb-local": "adsb_local",
    # RNode / GPS / test
    "rnode-info": "rnode_info", "rnode-tnc": "rnode_tnc", "rnode-normal": "rnode_normal",
    "rnode-wifi": "rnode_wifi", "rnode-bt": "rnode_bt",
    "rnode-wifi-on": "rnode_wifi", "rnode-wifi-off": "rnode_wifi_off",
    "gpsd-toggle": "gpsd",
    "gps-cgps": "gps_cgps", "gps-status": "gps_status",
    "ptt": "ptt_test", "tone": "tone_test", "ptt-off": "ptt_off",
}


def selected(cfg: dict, kind: str) -> int:
    """Indice dell'istanza d'interfaccia selezionata nel profilo (default 0)."""
    try:
        return int(cfg.get("iface_sel", {}).get(kind, 0))
    except (TypeError, ValueError):
        return 0


def selected_dev(cfg: dict, kind: str):
    """Device dell'istanza selezionata (es. plughw per audio, 'sdrN' per sdr)."""
    lst = enumerate_ifaces(cfg).get(kind) or []
    if not lst:
        return None
    i = selected(cfg, kind)
    if not (0 <= i < len(lst)):
        i = 0
    return lst[i].get("dev")


def enumerate_ifaces(cfg: dict) -> dict:
    """Istanze di interfaccia rilevate (multi-interfaccia: più audio/SDR) con flag `active`."""
    from . import gps as _gps, hardware, rnode as _rnode
    h = hw()
    ic = cfg.get("interfaces", {}) if isinstance(cfg, dict) else {}

    def _active(key, i=0):
        lst = ic.get(key)
        if isinstance(lst, bool):
            return lst
        if isinstance(lst, list):
            if i < len(lst):
                if isinstance(lst[i], dict):
                    return bool(lst[i].get("active", True))
                if isinstance(lst[i], bool):
                    return lst[i]
            return True
        return True

    out = {"audio": [], "rnode": [], "gps": [], "sdr": []}
    try:
        cm = set()
        try:
            cm = {d.get("plughw") for d in hardware.cm108_devices() if d.get("plughw")}
        except Exception:  # noqa: BLE001
            cm = set()
        cards = hardware.audio_cards()
        cfgdev = cfg.get("audio", {}).get("device")
        sel = [c for c in cards if c.get("plughw") in cm]
        if not sel:
            sel = [c for c in cards if c.get("plughw") == cfgdev]
        if not sel:
            sel = cards[:1]
        for i, c in enumerate(sel):
            out["audio"].append({"id": i, "dev": c.get("plughw"), "name": c.get("desc"),
                                 "digirig": c.get("plughw") in cm,
                                 "active": _active("audio", i)})
    except Exception:  # noqa: BLE001
        if h["audio"]:
            out["audio"].append({"id": 0, "dev": cfg.get("audio", {}).get("device"),
                                 "active": _active("audio", 0)})
    if h["rnode"]:
        out["rnode"].append({"id": 0, "dev": _rnode.find_port(), "active": _active("rnode", 0)})
    if h["gps"]:
        out["gps"].append({"id": 0, "dev": _gps.gps_tty(), "active": _active("gps", 0)})
    # SDR: solo dongle USB locali (i device SDR di rete stanno in `network.services`)
    try:
        entries = _sdr_entries()
    except Exception:  # noqa: BLE001
        entries = []
    for i, e in enumerate(entries):
        out["sdr"].append({"id": i, "dev": f"sdr{i}", "vidpid": e.get("vidpid"),
                           "desc": e.get("desc"), "active": _active("sdr", i)})
    # periferiche di rete (devices): stessa logica interfacce (aprs/reticulum/adsb/rnode)
    out.setdefault("aprs", [])
    out.setdefault("reticulum", [])
    out.setdefault("adsb", [])
    for d in (cfg.get("devices") or []):
        dt, host = d.get("type"), d.get("host")
        if not host:
            continue
        item = {"dev": host, "name": d.get("name"), "port": d.get("port"), "active": True}
        if dt == "lora-aprs":
            out["aprs"].append(dict(item, id=len(out["aprs"])))
        elif dt == "reticulum-tcp":
            out["reticulum"].append(dict(item, id=len(out["reticulum"])))
        elif dt == "adsb":
            out["adsb"].append(dict(item, id=len(out["adsb"])))
        elif dt == "rnode-wifi":
            out["rnode"].append(dict(item, id=len(out["rnode"])))
    return out


_IF_CACHE: dict = {"t": 0.0, "v": None}


def ifaces_cached(cfg: dict, ttl: float = 30.0) -> dict:
    """`enumerate_ifaces` con cache (evita aplay/lsusb/cm108 a ogni refresh)."""
    import time
    now = time.time()
    if _IF_CACHE["v"] is None or now - _IF_CACHE["t"] > ttl:
        _IF_CACHE["v"] = enumerate_ifaces(cfg)
        _IF_CACHE["t"] = now
    return _IF_CACHE["v"]


def _sdr_entries() -> list:
    """Dongle SDR USB da `lsusb` (VID/PID noti, vedi `_SDR_VIDS`): ``[{'vidpid','desc'}]``."""
    import subprocess
    try:
        out = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=3).stdout or ""
    except (OSError, subprocess.SubprocessError):
        return []
    res = []
    for line in out.splitlines():
        m = re.search(r"ID\s+([0-9a-f]{4}:[0-9a-f]{4})\s+(.*)$", line, re.I)
        if m and m.group(1).lower().startswith(_SDR_VIDS):
            res.append({"vidpid": m.group(1).lower(), "desc": m.group(2).strip()})
    return res


def iface_devices(cfg: dict, st: dict | None = None) -> dict:
    """Hardware per interfaccia: **istanze con nome esatto** + selezione + in uso.

    Ritorna ``{kind: {"instances": [{"label","dev","name"}], "selected": i,
    "present": bool, "running": bool, "count": int}}`` per audio/rnode/gps/sdr.
    Le label riportano l'hardware reale: audio -> ``Digirig [plughw:1,0]`` / ``<scheda> [plughw:…]``;
    rnode/gps -> ``/dev/ttyACM0 (10c4:ea60)``; sdr -> ``0bda:2838 Realtek …``.
    """
    from . import hardware, sdr as _sdr, status as S
    st = st or S.collect(cfg)
    ifs = ifaces_cached(cfg) or {}
    try:
        usb = hardware.usb_tty_map()
    except Exception:  # noqa: BLE001
        usb = {}
    sdrs = _sdr_entries()
    dw = bool(st["direwolf"]["running"])
    sc_app = None
    for name in ("fldigi", "js8call", "wsjtx", "freedv", "qsstv", "flmsg"):
        if _running_x(name):
            sc_app = name
            break
    try:
        sdr_app = _sdr.sdr_user()
    except Exception:  # noqa: BLE001
        sdr_app = None

    def label(kind, item, i):
        dev = str(item.get("dev") or "")
        nm = str(item.get("name") or "")
        if kind == "audio":
            if item.get("digirig"):
                return f"Digirig [{dev}]"
            return f"{nm} [{dev}]" if nm else dev
        if kind in ("rnode", "gps"):
            vp = usb.get(dev) or ""
            if not vp:
                return dev
            try:
                nm = hardware.usb_device_name(vp)
            except Exception:  # noqa: BLE001
                nm = ""
            return f"{dev} ({vp} · {nm})" if nm else f"{dev} ({vp})"
        if kind == "sdr":
            if item.get("net"):
                nm = item.get("name") or item.get("type") or "SDR"
                prt = item.get("port")
                return f"{nm} {dev}" + (f":{prt}" if prt else "")
            e = sdrs[i] if i < len(sdrs) else None
            if e:
                return f"{e['vidpid']} {e['desc']}"
            if item.get("vidpid"):
                return f"{item.get('vidpid')} {item.get('desc') or ''}".strip()
            return dev
        return dev

    rmode = str((cfg.get("rnode") or {}).get("mode") or "").lower()
    busy = {
        "audio": dw or bool(sc_app),
        # RNODE: dispositivo esterno -> "in uso" se rnsd lo usa oppure una nostra
        # modalita' RNode (TNC/NORMAL/WIFI/BT) e' attiva
        "rnode": bool(ifs.get("rnode")) and (bool(st["rnsd"]["running"]) or bool(rmode)),
        "gps": bool(st["gpsd"]["running"]),
        "sdr": bool(sdr_app),
    }
    out = {}
    for kind in ("audio", "rnode", "gps", "sdr"):
        lst = ifs.get(kind) or []
        inst = [{"label": label(kind, item, i), "dev": str(item.get("dev") or ""),
                 "name": str(item.get("name") or "")} for i, item in enumerate(lst)]
        sel = selected(cfg, kind)
        if inst and not (0 <= sel < len(inst)):
            sel = 0
        out[kind] = {"instances": inst, "selected": sel if inst else 0,
                     "present": bool(inst), "running": bool(busy.get(kind)),
                     "count": len(inst)}
    return out


def _running_x(name: str) -> bool:
    """True se l'app è in esecuzione (qualsiasi processo, via pgrep)."""
    import subprocess
    try:
        out = subprocess.run(["pgrep", "-x", name[:15]], capture_output=True, text=True,
                             timeout=3).stdout
    except Exception:  # noqa: BLE001
        return False
    return bool(out.strip())
