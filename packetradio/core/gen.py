"""Generatori: dal profilo centralizzato ai file di configurazione personali."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import CONFIG_DIR, call_with_ssid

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
    passcode = str(i.get("aprs_passcode") or "").strip()
    out = [
        "#==============================================================================",
        "#  direwolf.conf — generato da packetRadio Control",
        f"#  nominativo: {mycall_aprs}",
        "#  NOTA: la sorgente e' il profilo (~/.config/packetradio/config.json).",
        "#        rigenera con:  packetradio gen --overwrite",
        "#==============================================================================",
        "",
        "# --- Scheda audio (Digirig = codec CM108). Verifica con: aplay -l ---",
        f"ADEVICE  {a['device']}",
        "",
        "# 1 radio -> mono",
        f"ACHANNELS {a['channels']}",
        "CHANNEL 0",
        "",
        "# --- Nominativo ---",
        f"MYCALL  {mycall_aprs}",
        "",
        "# --- Modem (1200 AFSK / 2400 QPSK) ---",
        f"MODEM {a['modem']}",
        "",
        "# --- PTT (CM108 = GPIO del codec; opz. numero + /dev/hidrawN) ---",
        f"PTT  {_ptt(a)}",
        "",
        "# --- Porte client: KISS 8001 (kissattach/Reticulum), AGWPE 8000 (Pat) ---",
        "KISSPORT  8001",
        "AGWPORT   8000",
    ]
    if ap.get("enabled"):
        out += [
            "",
            "# --- IGate APRS (RX) ---",
            f"IGSERVER  {ap['igserver']}",
        ]
        if passcode:
            out.append(f"IGLOGIN   {i['callsign']} {passcode}")
        else:
            out.append("# IGLOGIN omesso: passcode APRS mancante nel profilo "
                       "(impostalo o lancia 'packetradio import')")
        out += [
            "IGTXLIMIT 6 10",
            "",
            "# --- Posizione (coordinate del profilo; overlay R = solo RX in IG) ---",
            'PBEACON sendto=IG delay=0:30 every=60:00 symbol="igate" overlay=R '
            f'lat={ap["lat"]} long={ap["lon"]} comment="{mycall_aprs} {ap["comment"]}"',
        ]
        if ap.get("beacon_rf"):
            out += [
                "",
                "# --- Beacon RF (TRASMETTE in aria) ---",
                'PBEACON delay=1 every=30 overlay=R symbol="igate" '
                f'lat={ap["lat"]} long={ap["lon"]} comment="{mycall_aprs} {ap["comment"]}"',
            ]
    out += ["", "# --- Digipeater ---"]
    if ap.get("digipeat"):
        out.append("DIGIPEAT 0 0 ^WIDE[3-7]-[1-7]$ ^WIDE[12]-[12]$")
    else:
        out.append("#DIGIPEAT 0 0 ^WIDE[3-7]-[1-7]$ ^WIDE[12]-[12]$")
    return "\n".join(out) + "\n"


def render_direwolf_packet2400(cfg: dict) -> str:
    i, a, p = cfg["identity"], cfg["audio"], cfg["packet_ip"]
    tnc_call = i.get("callsign_aprs") or call_with_ssid(i.get("callsign"), i.get("ssid"))
    return "\n".join([
        "# direwolf-packet-2400.conf — generato da packetRadio Control",
        "# SOLO packet 2400 (QPSK), niente APRS/iGate",
        "# MYCALL = nominativo del TNC Direwolf (identity.callsign_aprs, come l'APRS)",
        f"ADEVICE  {a['device']}",
        f"ACHANNELS {a['channels']}",
        "CHANNEL 0",
        f"MYCALL  {tnc_call}",
        "MODEM 2400",
        f"PTT  {_ptt(a)}",
        "KISSPORT  8001",
        "AGWPORT   8000",
    ]) + "\n"


def render_packetnet(cfg: dict) -> str:
    i, p, t = cfg["identity"], cfg["packet_ip"], cfg["transport"]
    kiss_mode = "serial" if t.get("mode") == "serial-tnc" else p.get("kiss_mode", "tcp")
    try:                      # porta KISS dell'istanza Direwolf selezionata (8001+2N)
        from . import process as _proc
        kiss_port = _proc.kiss_port(cfg)
    except Exception:  # noqa: BLE001
        kiss_port = p["kiss_port"]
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
        f'KISS_PORT="{kiss_port}"',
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
    pat["mycall"] = call_with_ssid(i["callsign"], w.get("ssid", 0))
    pat["locator"] = i.get("locator", "")
    if w.get("password"):
        pat["secure_login_password"] = w["password"]
    pat.setdefault("ax25", {})["engine"] = w.get("engine", "agwpe")
    pat.setdefault("agwpe", {})["addr"] = w.get("agwpe_addr", "localhost:8000")
    pat["listen"] = ["ax25"] if w.get("listen_ax25", True) else []
    return pat


def render_reticulum(cfg: dict) -> str:
    i, r = cfg["identity"], cfg["reticulum"]
    t = cfg.get("transport", {})
    enabled = "yes" if r.get("enabled") else "no"
    lines = [
        "",
        "  # Reticulum — interfacce (generato da packetRadio Control)",
        "  # Aggiungi sotto [interfaces] in ~/.reticulum/config",
        "  # 8001=KISS Direwolf/LoRa APRS  7633=RNode WiFi  4242=Reticulum TCP",
        "",
        "  # Direwolf/Digirig: KISS over TCP diretto (niente socat)",
        "  [[Digirig via Direwolf]]",
        "    type = TCPClientInterface",
        f"    enabled = {enabled}",
        "    target_host = 127.0.0.1",
        "    target_port = 8001",
        "    kiss_framing = yes",
        "",
        "  # Direwolf/Digirig: KISS su PTY (socat) - alternativa AX.25",
        "  [[Digirig via Direwolf (AX25)]]",
        "    type = AX25KISSInterface",
        "    enabled = no",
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
    ]
    if t.get("mode") in ("rnode", "heltec", "serial-tnc"):
        lines += [
            "",
            "  # RNode in modalita TNC (KISS seriale)",
            "  [[RNode TNC]]",
            "    type = KISSInterface",
            f"    enabled = {enabled}",
            f"    port = {t.get('serial_port') or '/dev/ttyACM0'}",
            f"    speed = {t.get('serial_baud', 115200)}",
            "    flow_control = false",
        ]
    for d in (cfg.get("devices") or []):
        dt, host, name = d.get("type"), d.get("host"), d.get("name", d.get("host", "?"))
        if not host:
            continue
        if dt == "lora-aprs":
            lines += [
                "",
                f"  # LoRa APRS: {name} (KISS TCP)",
                f"  [[{name}]]",
                "    type = TCPClientInterface",
                "    enabled = no",
                f"    target_host = {host}",
                f"    target_port = {d.get('port') or 8001}",
                "    kiss_framing = yes",
            ]
        elif dt == "rnode-wifi":
            lines += [
                "",
                f"  # RNode WiFi: {name} (KISS TCP)",
                f"  [[{name}]]",
                "    type = TCPClientInterface",
                "    enabled = no",
                f"    target_host = {host}",
                f"    target_port = {d.get('port') or 7633}",
                "    kiss_framing = yes",
            ]
        elif dt == "reticulum-tcp":
            lines += [
                "",
                f"  # Reticulum TCP: {name}",
                f"  [[{name}]]",
                "    type = TCPClientInterface",
                "    enabled = no",
                f"    target_host = {host}",
                f"    target_port = {d.get('port') or 4242}",
            ]
    return "\n".join(lines) + "\n"


def render_direwolf_tnc1200(cfg: dict) -> str:
    """Direwolf SOLO TNC 1200: KISS/AGWPE, nessun APRS/iGate/beacon/digipeat."""
    i, a = cfg["identity"], cfg["audio"]
    tnc_call = i.get("callsign_aprs") or call_with_ssid(i.get("callsign"), i.get("ssid"))
    return "\n".join([
        "# direwolf-tnc-1200.conf — generato da packetRadio Control",
        "# SOLO TNC 1200 (KISS 8001 / AGWPE 8000), nessun APRS/iGate/beacon",
        f"ADEVICE  {a['device']}",
        f"ACHANNELS {a['channels']}",
        "CHANNEL 0",
        f"MYCALL  {tnc_call}",
        "MODEM 1200",
        f"PTT  {_ptt(a)}",
        "KISSPORT  8001",
        "AGWPORT   8000",
    ]) + "\n"


def targets(cfg: dict | None = None) -> dict:
    """Mappa logica -> percorso del file personale (in home, FUORI dal repo)."""
    h = home()
    return {
        "direwolf": h / "direwolf.conf",
        "direwolf2400": CONFIG_DIR / "direwolf-packet-2400.conf",
        "direwolf1200": CONFIG_DIR / "direwolf-tnc-1200.conf",
        "packetnet": CONFIG_DIR / "packetnet.conf",
        "pat": h / ".config" / "pat" / "config.json",
        "reticulum": CONFIG_DIR / "reticulum-kiss-interface.txt",
    }


def render_all(cfg: dict) -> dict:
    """Calcola il contenuto di tutti i file personali (senza scrivere)."""
    t = targets(cfg)
    existing = None
    if t["pat"].is_file():
        try:
            existing = json.loads(t["pat"].read_text(encoding="utf-8"))
        except (ValueError, OSError):
            existing = None
    return {
        t["direwolf"]: render_direwolf(cfg),
        t["direwolf2400"]: render_direwolf_packet2400(cfg),
        t["direwolf1200"]: render_direwolf_tnc1200(cfg),
        t["packetnet"]: render_packetnet(cfg),
        t["pat"]: json.dumps(render_pat(cfg, existing), indent=2) + "\n",
        t["reticulum"]: render_reticulum(cfg),
    }


def _backup(paths) -> "Path | None":
    """Copia i file esistenti in ~/.local/state/packetradio/backup/<stamp>/."""
    import shutil
    import time
    from .config import STATE_DIR
    dest = STATE_DIR / "backup" / time.strftime("%Y%m%d-%H%M%S")
    saved = False
    for p in paths:
        p = Path(p)
        if p.is_file():
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / p.name)
            saved = True
    return dest if saved else None


def generate_all(cfg: dict, dry_run: bool = False, overwrite: bool = False):
    """Genera/aggiorna i file personali dal profilo.

    - dry_run=True: non scrive; ritorna {path: (vecchio, nuovo)}.
    - overwrite=False (DEFAULT SICURO): i file che esistono gia' NON vengono
      toccati (i loro valori vengono importati nel profilo); crea solo i mancanti.
    - overwrite=True: backup + sovrascrive tutti; ritorna [(path, stato)].
    """
    contents = render_all(cfg)
    if dry_run:
        diffs = {}
        for p, new in contents.items():
            old = ""
            if Path(p).is_file():
                try:
                    old = Path(p).read_text(encoding="utf-8")
                except OSError:
                    old = ""
            diffs[Path(p)] = (old, new)
        return diffs

    result = []
    if not overwrite:
        any_existing = False
        for p, text in contents.items():
            p = Path(p)
            if p.exists():
                any_existing = True
                result.append((p, "saltato (esiste)"))
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            if p.name == "config.json" and p.parent.name == "pat":
                try:
                    os.chmod(p, 0o600)
                except OSError:
                    pass
            result.append((p, "creato"))
        if any_existing:
            from . import importer
            from . import config as _C
            importer.import_into(cfg)
            _C.save_config(cfg)
        return result

    pcontents = {Path(k): v for k, v in contents.items()}
    any_change = False
    for p, text in pcontents.items():
        try:
            cur = p.read_text(encoding="utf-8") if p.is_file() else None
        except OSError:
            cur = None
        if cur != text:
            any_change = True
            break
    if any_change:
        _backup(pcontents.keys())
    for p, text in pcontents.items():
        changed = _write_if_changed(p, text)
        if p.name == "config.json" and p.parent.name == "pat":
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass
        result.append((p, "aggiornato" if changed else "invariato"))
    return result


def backup_personal():
    """Snapshot di tutti i file personali (+ profilo) in ~/.local/state/packetradio/backup/."""
    files = [CONFIG_DIR / "config.json"] + list(targets().values())
    return _backup(files)


def sync_on_start(cfg: dict):
    """Allinea i file dei tool al profilo (file unico), all'avvio dell'app/script.

    Ritorna None se il profilo non e' inizializzato (callsign N0CALL/vuoto): in tal
    caso NON tocca nulla.
    """
    i = cfg.get("identity", {}) or {}
    call = str(i.get("callsign") or "").strip()
    if not call or call.upper() == "N0CALL":
        return None
    return generate_all(cfg, overwrite=True)
