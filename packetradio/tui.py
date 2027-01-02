"""TUI (Textual) di packetRadio Control — layout futuristico con monitor live."""
from __future__ import annotations

import os
import threading

from rich.text import Text

from . import i18n
from .core import config as C
from .core import ax25, gen, hardware, monitor, process, ptt, status


def onoff(b: bool) -> str:
    return "●" if b else "○"


# nomi brevi per le interfacce di rete (strip IFACE)
_NET_SHORT = {
    "adsb": "ADSB", "lora-aprs": "LORA", "reticulum-tcp": "RNS",
    "rnode-wifi": "RNWIFI", "rtl-tcp": "RTLTCP", "spyserver": "SPY",
    "direwolf": "DW", "kiss-tnc": "KISS", "agwpe": "AGWPE",
}


def _missing() -> int:
    print("Serve la libreria 'textual':  pipx install textual")
    return 1


def _iface_lines(cfg: dict) -> list[str]:
    """Sezione CONFIGURAZIONE: interfacce attive + parametri RNode (da ~/.reticulum/config)."""
    try:
        from .core import reticulum as _rns, rnode as _rnode
        rp = _rns.rnode_params()
        d = _rnode.TNC_DEFAULTS
    except Exception:  # noqa: BLE001
        return []
    rn = cfg.get("rnode") or {}
    return [
        "== INTERFACCE (CONFIGURAZIONE) ==",
        "  -- RNODE: parametri da ~/.reticulum/config (RNodeInterface) --",
        f"  frequency     : {rp.get('frequency') or '-'}  bandwidth {rp.get('bandwidth') or '-'}",
        f"  txpower       : {rp.get('txpower') or '-'}  spreadingfactor {rp.get('spreadingfactor') or '-'}"
        f"  codingrate {rp.get('codingrate') or '-'}",
        f"  port          : {rp.get('port') or '-'}  enabled {rp.get('enabled') or '-'}",
        f"  default TNC   : freq {d['tnc_freq']} bw {d['tnc_bw']} txp {d['tnc_txp']} "
        f"sf {d['tnc_sf']} cr {d['tnc_cr']}",
        f"  wifi          : mode {rn.get('wifi_mode', 'OFF')}  ssid {rn.get('wifi_ssid') or '-'}",
        f"  bluetooth     : PIN {rn.get('bt_pin') or '123456'}  (pairing: rnodeconf -p)",
        f"  modalita      : {rn.get('mode') or 'off'}",
        "  (modifica i parametri nel file ~/.reticulum/config o via GUI CONFIGURAZIONE)",
    ]


def cfg_text(cfg: dict) -> str:
    """Vista testuale di tutti i valori attuali (per la scheda CONFIG)."""
    i, a, t = cfg["identity"], cfg["audio"], cfg["transport"]
    ap, p, w, r = cfg["aprs"], cfg["packet_ip"], cfg["winlink"], cfg["reticulum"]
    pc = "set" if i.get("aprs_passcode") else "*** MANCANTE ***"
    return "\n".join([
        f"ATTIVO: transport={t['mode']}  APRS={'on' if ap.get('enabled') else 'off'}  "
        f"Winlink={'on' if w.get('enabled') else 'off'}  Reticulum={'on' if r.get('enabled') else 'off'}",
        "== IDENTITA ==",
        f"  callsign      : {i['callsign']}",
        f"  ssid          : {i['ssid']}",
        f"  callsign_aprs : {i.get('callsign_aprs','')}",
        f"  locator       : {i['locator']}",
        f"  coordinate    : {i.get('lat', '')}, {i.get('lon', '')}",
        f"  aprs_passcode : {pc}",
        "== AUDIO / PTT ==",
        f"  device        : {a['device']}  channels {a.get('channels')}",
        f"  modem         : {a['modem']}",
        f"  ptt           : {a['ptt']}  {a.get('ptt_hid','')}",
        "== TRASPORTO ==",
        f"  mode          : {t['mode']}",
        f"  seriale       : {t['serial_port']} @ {t['serial_baud']}",
        f"  rnode tcp     : {t.get('rnode_host','')} : {t.get('rnode_port',7633)}",
        "== APRS ==",
        f"  {i18n.t('config.aprs_enabled')}: {ap['enabled']}",
        f"  igserver      : {ap['igserver']}",
        f"  beacon_rf     : {ap['beacon_rf']}  comment {ap.get('comment','')}",
        f"  posizione     : {ap['lat']} {ap['lon']}",
        "== PACKET IP ==",
        f"  enabled       : {p.get('enabled')}",
        f"  ip            : {p['ip']}  subnet {p['subnet']}",
        f"  ssid          : {p['ssid']}   freq {p.get('freq_mhz')}  baud {p['baud']}",
        f"  peer          : {p.get('peer_ip','')} {p.get('peer_callsign','')}",
        f"  kiss          : {p['kiss_mode']} {p.get('kiss_host','')}:{p.get('kiss_port',8001)}",
        f"  timing        : txdelay {p.get('txdelay')} txtail {p.get('txtail')} "
        f"persist {p.get('persist')} slottime {p.get('slottime')} mc_filter {p.get('filter_multicast')}",
        "== WINLINK (Pat) ==",
        f"  enabled       : {w.get('enabled')}",
        f"  mycall        : {C.call_with_ssid(i['callsign'], w.get('ssid', 0))}",
        f"  engine        : {w['engine']}",
        f"  agwpe         : {w['agwpe_addr']}",
        f"  {i18n.t('config.winlink_listen_ax25')}: {w['listen_ax25']}",
        f"  password      : {'set' if w.get('password') else '*** MANCANTE ***'}",
        "== RETICULUM ==",
        f"  {i18n.t('config.reticulum_enabled')}: {r['enabled']}   speed {r.get('kiss_speed')}",
        f"  contatti      : {len(r.get('contacts') or [])}",
        *_iface_lines(cfg),
        "== GENERALE ==",
        f"  theme         : {cfg.get('ui', {}).get('theme')}   map_port {cfg.get('map_port')}",
        f"  autostart     : {', '.join(cfg.get('tools', {}).get('autostart') or [])}",
    ])


def main() -> int:
    try:
        from textual import on
        from textual.app import App, ComposeResult
        from textual.containers import Horizontal, Vertical, VerticalScroll
        from textual.screen import ModalScreen
        from textual.widgets import (Button, Footer, Header, Input, RichLog, Static,
                                     TabbedContent, TabPane)
    except Exception:
        return _missing()

    class TncParams(ModalScreen):
        CSS = """
        TncParams { align: center middle; }
        #tncdlg { width: 66; height: auto; background: #050505; border: round #00ff9c; padding: 1 2; }
        #tncdlg Input { margin: 0 0 1 0; }
        """
        def __init__(self, cur: dict, defaults: dict):
            super().__init__()
            self.cur = cur or {}
            self.defaults = defaults or {}

        def compose(self) -> ComposeResult:
            with Vertical(id="tncdlg"):
                yield Static("TNC params: freq(Hz) bw(Hz) txp(dBm) sf(7-12) cr(5-8)", markup=False)
                for key, ph in (("tnc_freq", "freq Hz"), ("tnc_bw", "bw Hz"),
                                ("tnc_txp", "txp dBm"), ("tnc_sf", "sf 7-12"),
                                ("tnc_cr", "cr 5-8")):
                    val = str(self.cur.get(key) or self.defaults.get(key, ""))
                    yield Input(value=val, placeholder=ph, id=f"in-{key}")
                with Horizontal():
                    yield Button("Applica", id="tnc-ok")
                    yield Button("Annulla", id="tnc-cancel")

        @on(Button.Pressed)
        def _pressed(self, event) -> None:
            if event.button.id == "tnc-ok":
                res = {k: self.query_one(f"#in-{k}", Input).value.strip()
                       for k in ("tnc_freq", "tnc_bw", "tnc_txp", "tnc_sf", "tnc_cr")}
                self.dismiss(res)
            else:
                self.dismiss(None)

    class Ask(ModalScreen):
        CSS = """
        Ask { align: center middle; }
        #askdlg { width: 66; height: auto; background: #050505; border: round #00ff9c; padding: 1 2; }
        """
        def __init__(self, prompt: str, value: str = ""):
            super().__init__()
            self.prompt = prompt
            self.value = value

        def compose(self) -> ComposeResult:
            with Vertical(id="askdlg"):
                yield Static(self.prompt, markup=False)
                yield Input(value=self.value, id="ask-in")
                with Horizontal():
                    yield Button("OK", id="ask-ok")
                    yield Button("Annulla", id="ask-cancel")

        @on(Button.Pressed)
        def _pressed(self, event) -> None:
            if event.button.id == "ask-ok":
                self.dismiss(self.query_one("#ask-in", Input).value.strip())
            else:
                self.dismiss(None)

    class RadioApp(App):
        CSS = """
        Screen { background: #050505; color: #00ff9c; }
        #ident { color: #00ff9c; text-style: bold; padding: 0 1; height: 1; }
        #strip { color: #00ff9c; padding: 0 1; height: 3; }
        TabbedContent { height: 1fr; }
        TabPane { padding: 0; }
        #monitor { height: 1fr; background: #050505; border: round #4a3320; }
        Button { min-width: 10; margin: 0 1 0 0; background: #0b0a08; color: #b5865e;
                 border: round #4a3320; }
        Button.-style-default { background: #0b0a08; color: #b5865e; border: round #4a3320; }
        /* Il focus NON cambia l'aspetto: nessuna "selezione" che evidenzia le righe
           (prima il focus di Textual faceva sembrare selezionate entrambe le colonne).
           ATTIVO = arancio pieno (b-on), disponibile = neutro, assente = grigio. */
        Button:focus { background: #0b0a08; color: #b5865e; border: round #4a3320;
                       background-tint: transparent; }
        Button.b-ready { background: #0b0a08; color: #b5865e; border: round #4a3320; }
        Button.b-on { background: #ff7a00; color: #050505; border: round #ff7a00; }
        Button.b-on:hover { background: #ff9a3c; color: #050505; }
        Button:disabled { background: #050505; color: #3a322a; border: round #1a1512; }
        /* pulsante di ATTIVAZIONE compatto (inline con il titolo) */
        Button.act { height: 1; min-width: 8; margin: 0; padding: 0 1; border: none;
                     background: #1a2e1f; color: #00ff9c; }
        Button.act-on { background: #ff7a00; color: #050505; }
        .row { height: 3; }
        #monhint { color: #3a322a; padding: 0 1; }
        #cfgview, #periphst, #toolsst, #stazst { padding: 1 2; }
        .grp { color: #00ff9c; text-style: bold; padding: 0 1; height: 1; }
        /* titolo di SEZIONE: colore diverso + stacco dalla sezione precedente */
        .sect { color: #39c0ff; text-style: bold; padding: 0 1; height: 1; margin: 1 0 0 0; }
        .hdrrow { height: 1; margin: 1 0 0 0; }
        .hdr { height: 1; width: 1fr; padding: 0 1; color: #00ff9c; text-style: bold; }
        #toolsscroll { height: 1fr; }
        #toolscols { height: auto; }
        .col { width: 1fr; height: auto; padding: 0 1; }
        #periphscroll { height: 1fr; }
        #periphcols { height: 1fr; }
        #periphright { width: 1fr; height: 1fr; padding: 0 1; }
        #periphlog { height: 1fr; }
        #audsel, #sdrsel, #netlist { height: auto; }
        #audbox, #rnodebox, #gpsbox { height: auto; }
        .netrow { height: 1; margin: 1 0 0 0; }
        .netlbl { width: 1fr; color: #00ff9c; text-style: bold; padding: 0 1; }
        """
        BINDINGS = [
            ("q", "quit", "Quit"),
            ("r", "refresh", "Aggiorna"),
            ("g", "gen", "Genera"),
            ("o", "apply_overwrite", "Applica"),
            ("space", "toggle_pause", "Pausa"),
            ("c", "clear_mon", "Clear"),
            ("m", "toggle_mouse", "Mouse"),
            ("up", "sel_up", "Sel-"),
            ("down", "sel_down", "Sel+"),
        ]

        def __init__(self, cfg: dict):
            super().__init__()
            self.cfg = cfg
            self.tail = None
            self.mon_src = "direwolf"
            self.lines: list[str] = []
            self.paused = False
            self.sel = None
            self._n = 0
            self._mouse_on = True
            self._frozen = False
            self._svc_rows = []

        def compose(self) -> ComposeResult:
            yield Header(show_clock=True)
            yield Static("", id="ident", markup=False)
            yield Static("", id="strip", markup=False)
            with TabbedContent(initial=os.environ.get("PACKETRADIO_TUI_TAB") or "periph"):
                with TabPane(i18n.t("tabs.peripherals"), id="periph"):
                    with Horizontal(id="periphcols"):
                        with VerticalScroll(id="periphscroll"):
                            yield Static("RILEVA (hardware PC · dispositivi LAN/WiFi)", classes="sect")
                            with Horizontal(classes="row"):
                                yield Button("RILEVA", id="detect")
                                yield Button("SCAN RETE", id="net-scan")
                            yield Static("DISPOSITIVI IN RETE — SCAN RETE", classes="sect")
                            yield Vertical(id="netlist")
                            yield Static("INTERFACCE LOCALI — ● attiva · ○ disponibile · – assente",
                                         classes="sect")
                            with Horizontal(classes="hdrrow"):
                                yield Static("AUDIO", id="audiohdr", classes="hdr")
                                yield Button("ATTIVA", id="if-audio", classes="act")
                            with Vertical(id="audbox"):
                                with Vertical(id="audsel"):
                                    with Horizontal(classes="row"):
                                        yield Button("AUDIO 1", id="aud-0")
                                        yield Button("AUDIO 2", id="aud-1")
                                    with Horizontal(classes="row"):
                                        yield Button("AUDIO 3", id="aud-2")
                                        yield Button("AUDIO 4", id="aud-3")
                                yield Static("DIREWOLF — modem (usa l'audio selezionato)",
                                             classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("DW 1200", id="dw-aprs")
                                    yield Button("DW 2400", id="dw-2400")
                                    yield Button("DW TNC 1200", id="dw-tnc1200")
                                with Horizontal(classes="row"):
                                    yield Button("DW TNC 2400", id="dw-tnc2400")
                                    yield Button("DW STOP", id="stop-direwolf")
                                yield Static("TEST audio / PTT", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("PTT TEST", id="ptt")
                                    yield Button("PTT OFF", id="ptt-off")
                                    yield Button("TONE", id="tone")
                            with Horizontal(classes="hdrrow"):
                                yield Static("RNODE", id="rnodeinfo", classes="hdr")
                                yield Button("ATTIVA", id="if-rnode", classes="act")
                            with Vertical(id="rnodebox"):
                                with Horizontal(classes="row"):
                                    yield Button("INFO", id="rnode-info")
                                    yield Button("TNC", id="rnode-tnc")
                                    yield Button("NORMAL", id="rnode-normal")
                                with Horizontal(classes="row"):
                                    yield Button("WIFI", id="rnode-wifi")
                                    yield Button("BT", id="rnode-bt")
                            with Horizontal(classes="hdrrow"):
                                yield Static("GPS", id="gpsinfo", classes="hdr")
                                yield Button("ATTIVA", id="if-gps", classes="act")
                            with Vertical(id="gpsbox"):
                                with Horizontal(classes="row"):
                                    yield Button("STATUS", id="gps-status")
                                    yield Button("GPSD", id="gpsd-toggle")
                                    yield Button("CGPS", id="gps-cgps")
                            with Horizontal(classes="hdrrow"):
                                yield Static("SDR", id="sdrhdr", classes="hdr")
                                yield Button("ATTIVA", id="if-sdr", classes="act")
                            with Vertical(id="sdrsel"):
                                with Horizontal(classes="row"):
                                    yield Button("SDR 1", id="sdr-0")
                                    yield Button("SDR 2", id="sdr-1")
                                with Horizontal(classes="row"):
                                    yield Button("SDR 3", id="sdr-2")
                                    yield Button("SDR 4", id="sdr-3")
                        with Vertical(id="periphright"):
                            with Horizontal(classes="row"):
                                yield Button("MAPPA", id="map-open")
                                yield Button("IMP MAPPA", id="map-import")
                            with VerticalScroll(id="periphlog"):
                                yield Static("", id="periphst", markup=False)
                with TabPane(i18n.t("tabs.tools"), id="tools"):
                    with VerticalScroll(id="toolsscroll"):
                        with Horizontal(id="toolscols"):
                            with Vertical(classes="col"):
                                yield Static(i18n.t("cat.winlink"), classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("PAT", id="start-pat")
                                    yield Button("PAT STOP", id="stop-pat")
                                with Horizontal(classes="row"):
                                    yield Button("ICS-213", id="winlink-ics213")
                                    yield Button("APRI WEB", id="pat-web")
                                yield Static(i18n.t("cat.reticulum"), classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("RNSD", id="start-rnsd")
                                    yield Button("RNSD STOP", id="stop-rnsd")
                                    yield Button("RNS STATUS", id="rns-status")
                                with Horizontal(classes="row"):
                                    yield Button("NOMADNET", id="app-nomadnet")
                                    yield Button("RNX", id="app-rnx")
                                    yield Button("RNSH", id="app-rnsh")
                                with Horizontal(classes="row"):
                                    yield Button("RNCP", id="app-rncp")
                                    yield Button("CONTATTI", id="app-contacts")
                                yield Static("APRS (APRS-IS / RF)", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("IGATE", id="aprs-igate")
                                    yield Button("BEACON RF", id="aprs-beacon")
                                    yield Button("DIGIPEAT", id="aprs-digipeat")
                                with Horizontal(classes="row"):
                                    yield Button("YAAC", id="start-yaac")
                                    yield Button("YAAC STOP", id="stop-yaac")
                                yield Static("RNODE WiFi (trova SSID)", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("WF SCAN", id="wf-scan")
                            with Vertical(classes="col"):
                                yield Static(i18n.t("cat.packetip"), classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("AX25 UP", id="ax25-up")
                                    yield Button("AX25 DOWN", id="ax25-down")
                                with Horizontal(classes="row"):
                                    yield Button("TC UP", id="tc-up")
                                    yield Button("TC DOWN", id="tc-down")
                                yield Static("MODI DIGITALI", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("FLDIGI", id="app-fldigi")
                                    yield Button("FLMSG", id="app-flmsg")
                                    yield Button("JS8CALL", id="app-js8call")
                                with Horizontal(classes="row"):
                                    yield Button("WSJT-X", id="app-wsjtx")
                                    yield Button("FREEDV", id="app-freedv")
                                    yield Button("QSSTV", id="app-qsstv")
                                with Horizontal(classes="row"):
                                    yield Button("FLD MODO", id="fldigi-mode")
                                    yield Button("FLD FREQ", id="fldigi-freq")
                                    yield Button("FLD STATO", id="fldigi-status")
                                yield Static("SDR", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("GQRX", id="app-gqrx")
                                    yield Button("RTL433", id="rtl433-start")
                                    yield Button("RTL433 STOP", id="rtl433-stop")
                                with Horizontal(classes="row"):
                                    yield Button("DUMP1090", id="dump1090-start")
                                    yield Button("DUMP STOP", id="dump1090-stop")
                                    yield Button("ADS-B", id="adsb-open")
                                with Horizontal(classes="row"):
                                    yield Button("ADS-B 1090", id="adsb-local")
                                yield Static("EMERGENZA", classes="grp")
                                with Horizontal(classes="row"):
                                    yield Button("APRS POS", id="aprs-pos")
                                    yield Button("APRS SOS", id="aprs-sos")
                        yield Static("", id="toolsst", markup=False)
                with TabPane(i18n.t("tabs.monitor"), id="mon"):
                    yield RichLog(id="monitor", markup=False)
                    with Horizontal(classes="row"):
                        yield Button("PAUSA", id="mon-pause")
                        yield Button("CLEAR", id="mon-clear")
                        yield Button("DW", id="src-direwolf")
                        yield Button("PAT", id="src-pat")
                        yield Button("RNS", id="src-rnsd")
                        yield Button("STAZ", id="staz-refresh")
                        yield Button("STAZ AUTO", id="staz-auto")
                        yield Static(i18n.t("hint.select_line") + " · m mouse", id="monhint", markup=False)
                    yield Static("", id="stazst", markup=False)
                with TabPane(i18n.t("tabs.config"), id="config"):
                    with VerticalScroll():
                        yield Static("", id="cfgview", markup=False)
            yield Footer()

        # ---------- lifecycle ----------
        def on_mount(self) -> None:
            self.tail = monitor.LogTail(monitor.sources().get(self.mon_src))
            self.lines = self.tail.last_lines(200)
            self.refresh_header()
            self.refresh_cfg()
            self._render_monitor()
            self._apply_availability()
            self.set_interval(0.7, self._tick)
            self.set_timer(0.6, lambda: self._net("scan"))   # SCAN RETE automatico all'avvio

        def refresh_header(self) -> None:
            ident = C.call_with_ssid(self.cfg["identity"].get("callsign"),
                                     self.cfg["identity"].get("ssid"))
            try:
                self.query_one("#ident", Static).update(f"<> packetRadio CONTROL <>   {ident}")
            except Exception:
                pass
            try:
                st = status.collect(self.cfg)
                dw, pat, ax = st["direwolf"], st["pat"], st["ax25"]
                from .core import availability as _av
                h = _av.hw_cached()
                mk = _av.mark
                ap = self.cfg.get("aprs", {})
                dw_on = bool(dw["running"])
                ifs = _av.iface_devices(self.cfg, st=st)

                def _mif(k):
                    """● attiva nell'app · ○ disponibile · – assente"""
                    i = ifs.get(k) or {}
                    pres = bool(i.get("present"))
                    return mk(pres, pres and _av.iface_on(self.cfg, k))

                online = []
                for s in (self._svc_rows or []):
                    kind = str(s.get("kind") or "")
                    key = f"{s.get('host')}:{s.get('port')}"
                    act = key in (self.cfg.get("net_active") or [])
                    online.append(f"{_NET_SHORT.get(kind, kind[:6].upper())} {mk(True, act)}")
                net_txt = (" · " + " ".join(online)) if online else ""
                line1 = (f"IFACE audio {_mif('audio')} rnode {_mif('rnode')} "
                         f"gps {_mif('gps')} sdr {_mif('sdr')}{net_txt}")
                line2 = (f"SERV dw {mk(h['audio'], dw_on)} AGWPE:{onoff(dw['agwpe'])} KISS:{onoff(dw['kiss'])} "
                         f"| pat {mk(dw_on, pat['running'])} | rnsd {mk(dw_on or h['rnode'], st['rnsd']['running'])} "
                         f"| yaac {mk(True, st['yaac']['running'])} | ax0 {mk(dw_on, ax['present'])} "
                         f"| tnc0 {mk(dw_on, st['tncattach']['present'])} | gpsd {mk(h['gps'], st['gpsd']['running'])} "
                         f"| rtl433 {mk(h['sdr'], st['rtl433']['running'])} | dump1090 {mk(h['sdr'], st['dump1090']['running'])}")
                line3 = (f"APRS igate {mk(dw_on, bool(dw_on and ap.get('enabled')))} "
                         f"beacon_rf {mk(dw_on, bool(dw_on and ap.get('beacon_rf')))} "
                         f"digipeat {mk(dw_on, bool(dw_on and ap.get('digipeat')))}")
                self.query_one("#strip", Static).update(line1 + "\n" + line2 + "\n" + line3)
            except Exception:
                pass

        def refresh_cfg(self) -> None:
            try:
                self.query_one("#cfgview", Static).update(cfg_text(self.cfg))
            except Exception:
                pass

        def _render_monitor(self) -> None:
            try:
                log = self.query_one("#monitor", RichLog)
            except Exception:
                return
            log.clear()
            for i, line in enumerate(self.lines):
                kind = monitor.classify(line)
                txt = Text(line, style=monitor.COLORS.get(kind, "#00ff9c"))
                if self.sel == i:
                    txt.stylize("reverse")
                log.write(txt)

        def _tick(self) -> None:
            if self._frozen:
                return
            self._n += 1
            if self._n % 8 == 0:
                self._apply_availability()
            if self._n % 4 == 0:
                self.refresh_header()
            if self.paused:
                return
            new = self.tail.read_new() if self.tail else []
            if new:
                self.lines.extend(new)
                if len(self.lines) > 400:
                    drop = len(self.lines) - 400
                    self.lines = self.lines[drop:]
                    if self.sel is not None:
                        self.sel = max(0, self.sel - drop)
                self._render_monitor()

        # ---------- actions ----------
        def action_toggle_pause(self) -> None:
            self.paused = not self.paused
            self.notify("monitor IN PAUSA" if self.paused else "monitor live")

        def action_toggle_mouse(self) -> None:
            """Mouse capture ON/OFF: OFF = selezione nativa del terminale (tasto centrale)."""
            drv = getattr(self, "_driver", None)
            if drv is None:
                return
            self._mouse_on = not getattr(self, "_mouse_on", True)
            self._frozen = not self._mouse_on
            try:
                if self._mouse_on:
                    drv._enable_mouse_support()
                    self.notify("mouse ON (tasti/pulsanti)")
                else:
                    drv._disable_mouse_support()
                    self.notify("SELEZIONE: schermo fermo, seleziona + tasto centrale (m per uscire)")
            except Exception:  # noqa: BLE001
                pass

        def action_clear_mon(self) -> None:
            self.lines = []
            self.sel = None
            try:
                self.tail = monitor.LogTail(monitor.sources().get(self.mon_src))
                self.tail.last_lines(0)   # riallinea a EOF: le vecchie righe non tornano
            except Exception:  # noqa: BLE001
                pass
            try:
                self.query_one("#monitor", RichLog).clear()
            except Exception:  # noqa: BLE001
                pass
            self._render_monitor()
            self.notify("monitor pulito")

        def action_sel_up(self) -> None:
            if not self.lines:
                return
            self.sel = (len(self.lines) - 1) if self.sel is None else max(0, self.sel - 1)
            self._render_monitor()

        def action_sel_down(self) -> None:
            if not self.lines:
                return
            self.sel = 0 if self.sel is None else min(len(self.lines) - 1, self.sel + 1)
            self._render_monitor()

        def action_refresh(self) -> None:
            self.refresh_header()
            self.refresh_cfg()
            self._render_monitor()

        def action_gen(self) -> None:
            try:
                res = gen.generate_all(self.cfg)
                msg = "; ".join(f"{st} {p.name}" for p, st in res)
                self.notify(msg[:120])
            except Exception as e:  # noqa: BLE001
                self.notify(f"gen ERRORE: {e}")
            self.refresh_cfg()

        def action_apply_overwrite(self) -> None:
            try:
                res = gen.generate_all(self.cfg, overwrite=True)
                msg = "; ".join(f"{st} {p.name}" for p, st in res)
                if process.is_running("pat"):
                    process.stop("pat")
                    try:
                        process.start("pat", self.cfg)
                        msg += " | Pat riavviato"
                    except Exception as e:  # noqa: BLE001
                        msg += f" | Pat ERR {e}"
                self.notify(msg[:120])
            except Exception as e:  # noqa: BLE001
                self.notify(f"applica ERRORE: {e}")
            self.refresh_cfg()

        # ---------- buttons ----------
        def _safe(self, fn) -> None:
            try:
                res = fn()
            except Exception as e:  # noqa: BLE001
                res = f"ERRORE: {e}"
            try:
                self.query_one("#toolsst", Static).update(str(res))
            except Exception:
                pass

        def _set_static(self, wid: str, text: str) -> None:
            try:
                self.query_one(wid, Static).update(text)
            except Exception:  # noqa: BLE001
                pass

        def _bg(self, fn, wid: str) -> None:
            """Esegue fn() in un thread e mostra il risultato in #wid (non blocca la TUI)."""
            def run() -> None:
                try:
                    text = fn()
                except Exception as e:  # noqa: BLE001
                    text = f"ERRORE: {e}"
                try:
                    self.call_from_thread(self._set_static, wid, str(text))
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=run, daemon=True).start()

        def _rnode(self, action: str) -> None:
            def work() -> str:
                from .core import crypto, rnode
                port = self.cfg.get("transport", {}).get("serial_port") or "/dev/ttyACM0"
                rc = self.cfg.get("rnode", {})
                if action == "info":
                    r = rnode.info(port)
                elif action == "tnc":
                    r = rnode.tnc_with_params(port, rc)
                elif action == "normal":
                    r = rnode.normal_mode(port)
                elif action == "wifi-on":
                    ssid = crypto.decrypt_secret(rc.get("wifi_ssid") or "")
                    psk = crypto.decrypt_secret(rc.get("wifi_psk") or "")
                    if not ssid:
                        return ("WiFi non impostato: usa GUI (RNODE WIFI ON) oppure "
                                "packetradio rnode wifi-on --ssid X --psk Y")
                    r = rnode.wifi(port, "STATION", ssid or None, psk or None)
                else:
                    r = rnode.wifi(port, "OFF")
                return ("RNODE OK " if r["ok"] else "RNODE FAIL ") + r["detail"]
            self._bg(work, "#periphst")

        def _rnode_mode(self, mode: str) -> None:
            """ON/OFF (toggle) di una modalità RNode; le modalità sono esclusive."""
            def work() -> str:
                from .core import crypto, rnode
                rc = self.cfg.setdefault("rnode", {})
                cur = str(rc.get("mode") or "").lower()
                port = self.cfg.get("transport", {}).get("serial_port") or "/dev/ttyACM0"
                on = (cur != mode)
                if not on:  # OFF
                    if mode == "wifi":
                        r = rnode.wifi(port, "OFF")
                    elif mode == "bt":
                        r = rnode.bt_off(port)
                    elif mode == "tnc":
                        r = rnode.normal_mode(port)
                    else:
                        r = {"ok": True, "detail": "NORMAL già attivo"}
                    rc["mode"] = ""
                else:  # ON
                    if mode == "tnc":
                        r = rnode.tnc_with_params(port, rc)
                    elif mode == "normal":
                        r = rnode.normal_mode(port)
                    elif mode == "wifi":
                        ssid = crypto.decrypt_secret(rc.get("wifi_ssid") or "")
                        psk = crypto.decrypt_secret(rc.get("wifi_psk") or "")
                        if not ssid:
                            return ("WiFi non impostato: configura SSID/PSK in CONFIGURAZIONE "
                                    "oppure `packetradio rnode wifi-on --ssid X --psk Y`")
                        r = rnode.wifi(port, "STATION", ssid, psk or None)
                    else:
                        r = rnode.bt_on(port)
                    rc["mode"] = mode if r.get("ok") else ""
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    self.call_from_thread(self._apply_availability)
                except Exception:  # noqa: BLE001
                    pass
                pin = str(rc.get("bt_pin") or "123456")
                extra = f" · BT PIN {pin}" if mode == "bt" else ""
                return (f"RNODE {mode.upper()} {'ON' if on else 'OFF'}: "
                        + ("OK " if r["ok"] else "FAIL ") + r["detail"] + extra)
            self._bg(work, "#periphst")

        def _gps(self, action: str) -> None:
            def work() -> str:
                from .core import gps
                if action == "status":
                    st = gps.gpsd_running()
                    return (f"tty={gps.gps_tty() or '-'}  gpsd="
                            + (f"attivo ({st['device']})" if st["pids"] else "non attivo"))
                if action == "toggle":
                    st = gps.gpsd_running()
                    r = gps.stop() if st["pids"] else gps.start()
                    return ("OK " if r["ok"] else "FAIL ") + r["detail"]
                if action == "start":
                    r = gps.start()
                elif action == "stop":
                    r = gps.stop()
                elif action == "cgps":
                    r = gps.open_cgps_term()
                else:
                    r = gps.open_xgps()
                return ("OK " if r["ok"] else "FAIL ") + r["detail"]
            self._bg(work, "#periphst")

        def _net(self, action: str) -> None:
            def work() -> str:
                from .core import network
                rows = network.services(self.cfg)
                try:
                    self.call_from_thread(self._render_services, rows)
                except Exception:  # noqa: BLE001
                    pass
                if not rows:
                    return "nessuna interfaccia radio trovata in rete"
                return "\n".join(network.service_label(s) for s in rows)
            self._bg(work, "#periphst")

        def _render_services(self, rows: list) -> None:
            """Blocco per servizio radio (come quelli locali): titolo + ATTIVA + tool."""
            from .core import network
            box = self.query_one("#netlist")
            try:
                box.remove_children()
            except Exception:  # noqa: BLE001
                pass
            self._svc_rows = rows
            active_list = self.cfg.setdefault("net_active", [])
            for i, s in enumerate(rows):
                kind = str(s.get("kind") or "")
                key = f"{s.get('host')}:{s.get('port')}"
                on = key in active_list
                box.mount(Horizontal(
                    Static(f"{'●' if on else '○'} {network.service_label(s)}",
                           markup=False, classes="netlbl"),
                    Button("SPEGNI" if on else "ATTIVA", id=f"netact-{i}",
                           classes="act act-on" if on else "act"),
                    classes="netrow"))
                if not on:
                    continue
                items = []
                if kind == "adsb":
                    a = self.cfg.get("adsb") or {}
                    ports = s.get("ports") or ([s.get("port")] if s.get("port") else [30005])
                    names = {30003: "30003 SBS", 30005: "30005 Beast"}
                    for p in sorted({int(x) for x in ports if x}):
                        sel = (a.get("host") == s.get("host")
                               and int(a.get("port") or 0) == p)
                        items.append(Button(names.get(p, str(p)), id=f"netfeed-{i}-{p}",
                                            classes="b-on" if sel else ""))
                elif kind == "lora-aprs":
                    if s.get("web_port"):
                        items.append(Button("APRI WEB", id=f"netweb-{i}"))
                    items.append(Button("KISS APRS", id=f"netkiss-{i}"))
                elif kind in ("rtl-tcp", "spyserver"):
                    items.append(Button("ATTIVA SDR IP", id=f"netsdr-{i}"))
                elif kind == "reticulum-tcp":
                    items.append(Button("AGGIUNGI RNS", id=f"netrns-{i}"))
                elif kind == "rnode-wifi":
                    items.append(Button("AGGIUNGI RNODE", id=f"netrnode-{i}"))
                elif kind in ("direwolf", "kiss-tnc", "agwpe"):
                    items.append(Button("PACKET", id=f"netpkt-{i}"))
                elif s.get("web_port"):
                    items.append(Button("APRI WEB", id=f"netweb-{i}"))
                if items:
                    box.mount(Horizontal(*items, classes="row"))

        def _svc_do(self, action: str, idx: int) -> None:
            from .core import network  # noqa: F401
            rows = getattr(self, "_svc_rows", [])
            if not (0 <= idx < len(rows)):
                return
            s = rows[idx]

            def work() -> str:
                if action == "web":
                    import webbrowser
                    port = s.get("web_port") or s.get("port") or 80
                    url = f"http://{s['host']}:{port}"
                    webbrowser.open(url)
                    return f"APRI WEB {url}"
                if action == "feed":
                    from .core import network
                    r = network.register_adsb_feed(self.cfg, s["host"], s.get("port"),
                                                   s.get("web_port"))
                    C.save_config(self.cfg)
                    return r["detail"]
                if action == "kiss":
                    from .core import network
                    r = network.register_lora_kiss(self.cfg, s.get("name") or s["host"],
                                                   s["host"], s.get("port"), s.get("web_port"))
                    C.save_config(self.cfg)
                    return r["detail"]
                if action == "sdr":
                    sd = self.cfg.setdefault("sdr", {})
                    sd["tcp_host"] = s["host"]
                    sd["tcp_port"] = int(s.get("port") or 1234)
                    C.save_config(self.cfg)
                    return (f"SDR via IP attivato: {s['host']}:{sd['tcp_port']} "
                            "→ ora GQRX/RTL433 in TOOLS")
                if action == "rns":
                    from .core import reticulum
                    return reticulum.add_tcp_interface(self.cfg, s["host"],
                                                       int(s.get("port") or 4242))["detail"]
                if action == "rnode":
                    from .core import reticulum
                    return reticulum.set_rnode_tcp(self.cfg, s["host"],
                                                   int(s.get("port") or 7633))["detail"]
                if action == "pkt":
                    pi = self.cfg.setdefault("packet_ip", {})
                    pi["kiss_host"] = s["host"]
                    pi["kiss_port"] = int(s.get("port") or 8001)
                    C.save_config(self.cfg)
                    return (f"PACKET: KISS {s['host']}:{pi['kiss_port']} impostato "
                            "(packet_ip.kiss_host)")
                return "azione sconosciuta"
            self._bg(work, "#periphst")

        def _map_import_do(self, path: str) -> None:
            if not path:
                return

            def work() -> str:
                from .core import tiles
                from .core.config import STATE_DIR
                if str(path).lower().endswith(".pbf") and not tiles.tilemaker_exe():
                    return "IMP FAIL: tilemaker non installato (sudo apt install tilemaker)"
                logp = STATE_DIR / f"tilemaker-{tiles.default_layer_name(path)}.log"
                res = tiles.import_map(self.cfg, path, log_path=logp)
                if not res.get("ok"):
                    return "IMP FAIL " + str(res.get("detail"))
                nm = res.get("name") or tiles.default_layer_name(res.get("path", ""))
                return (f"IMP OK {res.get('detail')} | layer '{nm}' "
                        f"(default: packetradio config set map_default_layer {nm})")
            self._bg(work, "#periphst")

        @staticmethod
        def _style_btn(b, st: str) -> None:
            """Stato visivo del pulsante: absent=grigio/disabilitato, ready=neutro,
            active=verde pieno. Il focus non cambia il colore (vedi CSS)."""
            b.disabled = (st == "absent")
            try:
                b.set_class(st == "active", "b-on")
                b.set_class(st == "ready", "b-ready")
            except Exception:  # noqa: BLE001
                pass

        def _wifi_scan(self) -> None:
            """WF SCAN: reti WiFi vicine (per configurare l'RNode in modalita' WiFi)."""
            def work() -> str:
                from .core import wifi as W
                nets = W.wifi_scan()
                if not nets:
                    return "nessuna rete WiFi (nmcli/iw non disponibile?)"
                return "WiFi: " + ", ".join(str(n.get("ssid")) for n in nets[:12])
            self._bg(work, "#periphst")

        def _apply_availability(self) -> None:
            try:
                from .core import availability, status as _st
                st = _st.collect(self.cfg)
                acts = availability.actions(self.cfg, st=st)
                devs = availability.iface_devices(self.cfg, st=st)
            except Exception:  # noqa: BLE001
                return
            # unica tabella condivisa (start + stop + controlli): stato coerente ovunque
            for bid, key in availability.BUTTON_ACTIONS.items():
                a = acts.get(key)
                if not a:
                    continue
                try:
                    b = self.query_one(f"#{bid}", Button)
                except Exception:  # noqa: BLE001
                    continue
                self._style_btn(b, a.get("state", "absent"))
            # titoli interfacce: pallino = ● IN USO · ○ disponibile · – assente
            mk = availability.mark
            rc = self.cfg.get("rnode") or {}
            rmode = str(rc.get("mode") or "").lower()
            pin = str(rc.get("bt_pin") or "123456")

            def _hdr(wid, kind, name, extra=""):
                d = devs.get(kind) or {}
                inst = d.get("instances") or []
                pres = bool(d.get("present"))
                dot = mk(pres, pres and availability.iface_on(self.cfg, kind))
                if inst:
                    labels = " ; ".join(i.get("label") or "?" for i in inst[:2])
                    if len(inst) > 2:
                        labels += f" (+{len(inst) - 2})"
                    txt = f"{dot} {name} · {labels}{extra}"
                else:
                    txt = f"{dot} {name} · assente"
                self._set_static(wid, txt)

            _hdr("#audiohdr", "audio", "AUDIO")
            _hdr("#rnodeinfo", "rnode", "RNODE", f" · {rmode}" if rmode else "")
            _hdr("#gpsinfo", "gps", "GPS")
            _hdr("#sdrhdr", "sdr", "SDR")

            # pulsanti ATTIVA/SPEGNI delle interfacce locali (toggle interfaces.*)
            for kind, bid in (("audio", "if-audio"), ("rnode", "if-rnode"),
                              ("gps", "if-gps"), ("sdr", "if-sdr")):
                try:
                    b = self.query_one(f"#{bid}", Button)
                except Exception:  # noqa: BLE001
                    continue
                on = availability.iface_on(self.cfg, kind)
                b.label = "SPEGNI" if on else "ATTIVA"
                try:
                    b.set_class(on, "act-on")
                except Exception:  # noqa: BLE001
                    pass

            # tool dei blocchi locali: visibili SOLO se l'interfaccia e' attiva
            for kind, box in (("audio", "#audbox"), ("rnode", "#rnodebox"),
                              ("gps", "#gpsbox")):
                try:
                    self.query_one(box).display = availability.iface_on(self.cfg, kind)
                except Exception:  # noqa: BLE001
                    pass

            # selettore istanza AUDIO / SDR: visibile SOLO se attiva e con più device
            for kind, tag, box in (("audio", "aud", "#audsel"), ("sdr", "sdr", "#sdrsel")):
                d = devs.get(kind) or {}
                inst = d.get("instances") or []
                sel = int(d.get("selected") or 0)
                multi = len(inst) > 1
                try:
                    self.query_one(box).display = multi and availability.iface_on(self.cfg, kind)
                except Exception:  # noqa: BLE001
                    pass
                for i in range(4):
                    try:
                        b = self.query_one(f"#{tag}-{i}", Button)
                    except Exception:  # noqa: BLE001
                        continue
                    if multi and i < len(inst):
                        b.label = f"{i + 1}: {inst[i].get('label') or '–'}"
                        b.display = True
                        self._style_btn(b, "active" if i == sel else "ready")
                    else:
                        b.display = False

        def _staz(self) -> None:
            def work() -> str:
                from .core import aprs_ingest, locator
                st = aprs_ingest.collect(self.cfg, kiss_seconds=1.0)
                if not st:
                    return "nessuna stazione APRS ricevuta"
                home = locator.origin(self.cfg)
                loc = (self.cfg.get("identity", {}) or {}).get("locator") or ""
                lines = []
                for s in locator.sort_by_distance(st, home):
                    rel = locator.rel(home, s.get("lat", 0.0), s.get("lon", 0.0))
                    dist = locator.fmt_rel(rel) or "      -"
                    lines.append(f"{s['call']:<10} {s['lat']:.4f},{s['lon']:.4f} {dist} "
                                 f"[{s.get('source', '')}] {str(s.get('comment', ''))[:24]}")
                head = f"{len(st)} stazioni APRS"
                head += (f" — distanza/azimut dal locator {loc}:" if home
                         else " (locator assente: imposta identity.locator):")
                return head + "\n" + "\n".join(lines[:40])
            self._bg(work, "#stazst")

        def _rns_status(self) -> None:
            def work() -> str:
                from .core import network, reticulum as rnsx, status as st
                sync = rnsx.sync_rnode_ip(self.cfg)
                txt = st.rns_status_text(self.cfg)
                ip = network.find_rnode_wifi_ip()
                return f"{txt}\nrnode-wifi-ip={ip or '-'}\nsync: {sync.get('detail', '')}"
            self._bg(work, "#toolsst")

        def _tnc_dialog(self) -> None:
            from .core import rnode
            def done(res) -> None:
                if not res:
                    return
                self.cfg.setdefault("rnode", {}).update(res)
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass
                self._rnode("tnc")
            self.push_screen(TncParams(self.cfg.get("rnode", {}), rnode.TNC_DEFAULTS), done)

        def _ask(self, prompt: str, cb, value: str = "") -> None:
            def done(res) -> None:
                if res is not None:
                    cb(res)
            self.push_screen(Ask(prompt, value), done)

        def _app_launch(self, key: str, args=None) -> None:
            def work() -> str:
                from .core import audio, apps
                c = audio.conflict_for(key)
                if c:
                    return "STOP: " + c
                r = apps.launch(key, args)
                return ("OK " if r["ok"] else "FAIL ") + r["detail"]
            self._bg(work, "#toolsst")

        def _rtl433(self, action: str) -> None:
            def work() -> str:
                from .core import sdr
                if action == "start":
                    sd = self.cfg.get("sdr") or {}
                    r = sdr.start_rtl433(host=sd.get("tcp_host") or None,
                                         port=sd.get("tcp_port"))
                    return ("OK " if r["ok"] else "FAIL ") + r["detail"]
                return f"rtl_433 fermati: {sdr.stop_rtl433()}"
            self._bg(work, "#toolsst")

        def _dump1090(self, action: str) -> None:
            def work() -> str:
                from .core import sdr
                if action == "start":
                    r = sdr.start_dump1090()
                    return ("OK " if r["ok"] else "FAIL ") + r["detail"]
                return f"dump1090 fermati: {sdr.stop_dump1090()}"
            self._bg(work, "#toolsst")

        def _aprs(self, action: str) -> None:
            def work() -> str:
                from .core import aprs_tx
                r = aprs_tx.sos(self.cfg) if action == "sos" else aprs_tx.position(self.cfg)
                return ("OK " if r["ok"] else "FAIL ") + r["detail"]
            self._bg(work, "#toolsst")

        def _fldigi(self, action: str) -> None:
            fc = self.cfg.get("fldigi", {}) or {}
            if action == "mode":
                self._ask("fldigi: modo (es. PSK31, RTTY, CW, OLIVIA)",
                          lambda v: self._fldigi_do("mode", v),
                          str(fc.get("mode") or "PSK31"))
                return
            if action == "freq":
                self._ask("fldigi: frequenza (Hz | kHz | MHz: es. 14074000, 7074k, 7.074)",
                          lambda v: self._fldigi_do("freq", v),
                          str(fc.get("freq") or "7.074"))
                return
            self._fldigi_do("status", "")

        def _fldigi_do(self, action: str, value: str) -> None:
            if action in ("mode", "freq") and value:
                fc = self.cfg.setdefault("fldigi", {})
                fc["mode" if action == "mode" else "freq"] = value
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass

            def work() -> str:
                from .core import fldigi
                if action == "mode":
                    r = fldigi.set_mode(self.cfg, value)
                elif action == "freq":
                    hz = fldigi.parse_freq(value)
                    if not hz:
                        return f"frequenza non valida: {value}"
                    r = fldigi.set_freq(self.cfg, hz)
                else:
                    r = fldigi.status(self.cfg)
                return ("FLDIGI OK " if r["ok"] else "FLDIGI FAIL ") + r["detail"]
            self._bg(work, "#toolsst")

        def _winlink(self, action: str) -> None:
            w = self.cfg.get("winlink", {}) or {}
            if action == "ics213":
                self._ask("ICS-213 → destinatario (es. RMCALL o CALL@winlink.org)",
                          lambda to: self._ask(
                              "ICS-213 → oggetto",
                              lambda s: self._ask(
                                  "ICS-213 → testo del messaggio",
                                  lambda m: self._winlink_do("ics213", to, s, m),
                                  "ICS-213"),
                              "ICS-213"),
                          str(w.get("gateway") or ""))
                return
            self._winlink_do("connect")

        def _winlink_do(self, action: str, to: str = "", subject: str = "",
                        message: str = "") -> None:
            def work() -> str:
                from .core import winlink
                if action == "ics213":
                    if not (to and message):
                        return "ICS-213: destinatario e messaggio obbligatori"
                    r = winlink.send_ics213(self.cfg, to, subject=subject or "ICS-213",
                                            message=message, post=True)
                    return ("WINLINK OK " if r["ok"] else "WINLINK FAIL ") + r["detail"]
                r = winlink.connect(self.cfg)
                return ("WINLINK OK " if r["ok"] else "WINLINK FAIL ") + r["detail"]
            self._bg(work, "#toolsst")

        def _app_contact_flow(self, key: str) -> None:
            from .core import reticulum as rns
            names = [c.get("name", "") for c in rns.contacts(self.cfg)]
            hint = (("contatti: " + ", ".join(names)) if names
                    else "nessun contatto (CLI: packetradio contacts add <nome> <hash>)")
            self._ask(f"{key} → destinazione\n{hint}", lambda v: self._app_dest(key, v))

        def _app_dest(self, key: str, value: str) -> None:
            from .core import reticulum as rns
            dest = rns.resolve(self.cfg, value)
            if key == "rnsh":
                self._app_launch("rnsh", [dest])
            elif key == "rncp":
                self._ask("RNCP file da inviare (path):",
                          lambda f: self._app_launch("rncp", [f, dest]))
            else:
                self._ask("RNX comando (opzionale):",
                          lambda c: self._app_launch("rnx", [dest] + ([c] if c else [])))

        def _contacts_show(self) -> None:
            from .core import reticulum as rns
            cs = rns.contacts(self.cfg)
            txt = "\n".join(f"{c.get('name', '')}  {c.get('destination', '')}" for c in cs) \
                or "nessun contatto (CLI: packetradio contacts add <nome> <hash>)"
            self._set_static("#toolsst", txt)

        @on(Button.Pressed)
        def _btn(self, event) -> None:
            bid = event.button.id or ""
            if bid.startswith("src-"):
                self.mon_src = bid[len("src-"):]
                self.sel = None
                self.tail = monitor.LogTail(monitor.sources().get(self.mon_src))
                self.lines = self.tail.last_lines(200)
                self._render_monitor()
                self.notify(f"monitor: {self.mon_src}")
            elif bid.startswith(("aud-", "sdr-")):
                tag, _, idx = bid.partition("-")
                kind = "audio" if tag == "aud" else "sdr"
                try:
                    i = int(idx)
                except ValueError:
                    i = 0
                self.cfg.setdefault("iface_sel", {})[kind] = i
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass
                self._apply_availability()
                self.notify(f"{kind}: istanza {i + 1} selezionata")
            elif bid == "staz-refresh":
                self._staz()
            elif bid == "staz-auto":
                def _auto_work() -> str:
                    from .core import aprs_ingest
                    run = aprs_ingest.auto_status()["running"]
                    r = aprs_ingest.stop_auto() if run else aprs_ingest.start_auto(self.cfg)
                    st = aprs_ingest.auto_status()
                    return f"{r['detail']} · stazioni={st['stations']} ticks={st['ticks']}"
                self._bg(_auto_work, "#stazst")
            elif bid == "map-open":
                def _work() -> str:
                    from .core import mapserver
                    r = mapserver.open_map(self.cfg)
                    return ("OK " if r["ok"] else "FAIL ") + r["detail"]
                self._bg(_work, "#periphst")
            elif bid == "map-import":
                self._ask("Importa mappa: file .osm.pbf / .mbtiles o cartella di tile",
                          lambda p: self._map_import_do(p))
            elif bid == "rns-status":
                self._rns_status()
            elif bid == "app-nomadnet":
                self._app_launch("nomadnet")
            elif bid == "app-rnx":
                self._app_contact_flow("rnx")
            elif bid == "app-rnsh":
                self._app_contact_flow("rnsh")
            elif bid == "app-rncp":
                self._app_contact_flow("rncp")
            elif bid == "app-contacts":
                self._contacts_show()
            elif bid.startswith("app-"):
                self._app_launch(bid[len("app-"):])
            elif bid == "rtl433-start":
                self._rtl433("start")
            elif bid == "rtl433-stop":
                self._rtl433("stop")
            elif bid == "dump1090-start":
                self._dump1090("start")
            elif bid == "dump1090-stop":
                self._dump1090("stop")
            elif bid == "aprs-pos":
                self._aprs("pos")
            elif bid == "aprs-sos":
                self._aprs("sos")
            elif bid in ("aprs-igate", "aprs-beacon", "aprs-digipeat"):
                key = {"aprs-igate": "enabled", "aprs-beacon": "beacon_rf",
                       "aprs-digipeat": "digipeat"}[bid]
                ap = self.cfg.setdefault("aprs", {})
                ap[key] = not bool(ap.get(key))
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass
                self._apply_availability()
                self.refresh_header()
                self.notify(f"APRS {key}: {'ON' if ap[key] else 'OFF'}")
            elif bid in ("rnode-tnc", "rnode-normal", "rnode-wifi", "rnode-bt"):
                self._rnode_mode(bid[len("rnode-"):])
            elif bid == "adsb-open":
                def _adsb_work() -> str:
                    import webbrowser
                    from .core import sdr
                    r = sdr.start_adsb_client(self.cfg)
                    url = r.get("url") or sdr.TAR1090_URL
                    if r.get("ok"):
                        webbrowser.open(url)
                    return (("ADS-B OK " if r["ok"] else "ADS-B FAIL ") + r["detail"])
                self._bg(_adsb_work, "#toolsst")
            elif bid == "adsb-local":
                def _adsb_local_work() -> str:
                    import webbrowser
                    from .core import sdr
                    r = sdr.start_adsb_local(self.cfg)
                    if r.get("ok") and r.get("url"):
                        webbrowser.open(r["url"])
                    return ("ADS-B 1090 OK " if r["ok"] else "ADS-B 1090 FAIL ") + r["detail"]
                self._bg(_adsb_local_work, "#toolsst")
            elif bid == "pat-web":
                def _pat_web_work() -> str:
                    import webbrowser
                    url = "http://127.0.0.1:8080"
                    webbrowser.open(url)
                    return f"APRI WEB Pat: {url}"
                self._bg(_pat_web_work, "#toolsst")
            elif bid.startswith("fldigi-"):
                self._fldigi(bid[len("fldigi-"):])
            elif bid.startswith("winlink-"):
                self._winlink(bid[len("winlink-"):])
            elif bid.startswith("netfeed-"):
                parts = bid.split("-")
                try:
                    i = int(parts[1])
                except (IndexError, ValueError):
                    i = 0
                port = None
                if len(parts) > 2:
                    try:
                        port = int(parts[2])
                    except ValueError:
                        port = None
                rows = getattr(self, "_svc_rows", [])
                if 0 <= i < len(rows):
                    s = rows[i]
                    a = self.cfg.setdefault("adsb", {})
                    cur_port = int(a.get("port") or 0)
                    if (a.get("host") == s.get("host")
                            and cur_port == int(port or s.get("port") or 0)):
                        a["host"] = ""          # toggle off
                        msg = "feed ADS-B rimosso"
                    else:
                        from .core import network as _net
                        r = _net.register_adsb_feed(self.cfg, s["host"],
                                                    port or s.get("port"), s.get("web_port"))
                        msg = r["detail"]
                    try:
                        C.save_config(self.cfg)
                    except Exception:  # noqa: BLE001
                        pass
                    self._render_services(rows)
                    self.notify(msg)
            elif bid.startswith("if-"):
                kind = bid[len("if-"):]
                from .core import availability as _av2
                cur = _av2.iface_on(self.cfg, kind)
                _av2.set_iface(self.cfg, kind, not cur)
                try:
                    C.save_config(self.cfg)
                except Exception:  # noqa: BLE001
                    pass
                self._apply_availability()
                self.notify(f"interfaccia {kind}: {'attivata' if not cur else 'disattivata'}")
            elif bid.startswith("netact-"):
                _, _, idx = bid.partition("-")
                try:
                    i = int(idx)
                except ValueError:
                    i = 0
                rows = getattr(self, "_svc_rows", [])
                if 0 <= i < len(rows):
                    s = rows[i]
                    key = f"{s.get('host')}:{s.get('port')}"
                    act = self.cfg.setdefault("net_active", [])
                    if key in act:
                        act.remove(key)
                    else:
                        act.append(key)
                    try:
                        C.save_config(self.cfg)
                    except Exception:  # noqa: BLE001
                        pass
                    self._render_services(rows)
                    self.notify(f"{s.get('kind')} {key}: "
                                + ("attivata" if key in act else "disattivata"))
            elif bid.startswith("rnode-"):
                self._rnode(bid[len("rnode-"):])
            elif bid.startswith(("netweb-", "netsdr-", "netrns-", "netpkt-",
                                 "netfeed-", "netkiss-", "netrnode-")):
                tag, _, idx = bid.partition("-")
                act_map = {"netweb": "web", "netsdr": "sdr", "netrns": "rns", "netpkt": "pkt",
                           "netfeed": "feed", "netkiss": "kiss", "netrnode": "rnode"}
                try:
                    i = int(idx)
                except ValueError:
                    i = 0
                self._svc_do(act_map.get(tag, "web"), i)
            elif bid == "gpsd-toggle":
                self._gps("toggle")
            elif bid.startswith("gps-"):
                self._gps(bid[len("gps-"):])
            elif bid.startswith("net-"):
                self._net(bid[len("net-"):])
            elif bid == "dw-aprs":
                self._safe(lambda: process.start_direwolf(self.cfg, "aprs"))
            elif bid == "dw-2400":
                self._safe(lambda: process.start_direwolf(self.cfg, "2400"))
            elif bid == "dw-tnc1200":
                self._safe(lambda: process.start_direwolf(self.cfg, "tnc1200"))
            elif bid == "dw-tnc2400":
                self._safe(lambda: process.start_direwolf(self.cfg, "tnc2400"))
            elif bid == "tc-up":
                self._safe(lambda: process.start_tncattach(self.cfg))
            elif bid == "tc-down":
                self._safe(lambda: f"tncattach fermati: {process.stop_tncattach()}")
            elif bid.startswith("start-"):
                tool = bid[len("start-"):]
                self._safe(lambda t=tool: process.start(t, self.cfg))
            elif bid.startswith("stop-"):
                tool = bid[len("stop-"):]
                self._safe(lambda t=tool: process.stop(t))
            elif bid == "ax25-up":
                r = ax25.up(self.cfg)
                self.query_one("#toolsst", Static).update(
                    ("AX25 UP OK " if r["ok"] else "AX25 UP FAIL ") + r["detail"])
            elif bid == "ax25-down":
                r = ax25.down(self.cfg)
                self.query_one("#toolsst", Static).update(
                    ("AX25 DOWN OK " if r["ok"] else "AX25 DOWN FAIL ") + r["detail"])
            elif bid == "wf-scan":
                self._wifi_scan()
            elif bid == "detect":
                from .core import peripherals
                self.query_one("#periphst", Static).update(peripherals.format_report())
            elif bid == "ptt":
                r = ptt.test_ptt(self.cfg, seconds=2.0)
                self.query_one("#periphst", Static).update(
                    ("PTT OK " if r["ok"] else "PTT FAIL ") + f"{r['method']}: {r['detail']}")
            elif bid == "ptt-off":
                r = ptt.release(self.cfg)
                self.query_one("#periphst", Static).update(
                    ("PTT OFF OK " if r["ok"] else "PTT OFF FAIL ") + f"{r['method']}: {r['detail']}")
            elif bid == "tone":
                r = ptt.test_tone(self.cfg, seconds=1.0)
                self.query_one("#periphst", Static).update(
                    ("TONE OK " if r["ok"] else "TONE FAIL ") + r["detail"])
            elif bid == "mon-pause":
                self.action_toggle_pause()
            elif bid == "mon-clear":
                self.action_clear_mon()
            self.refresh_header()

    _cfg = C.load_config()
    i18n.set_lang(_cfg.get("ui", {}).get("lang"))
    gen.sync_on_start(_cfg)
    RadioApp(_cfg).run()
    return 0
