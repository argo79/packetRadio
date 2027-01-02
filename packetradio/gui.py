"""GUI desktop (Tkinter) di packetRadio Control — tema cyber, 3 sezioni:
TOOLS (avvia/ferma) · PERIFERICHE (rileva + test PTT/audio) · CONFIGURAZIONE.
"""
from __future__ import annotations

import threading

from . import i18n
from . import theme as T
from .core import config as C
from .core import gen, hardware, monitor, process, ptt, status


def main() -> int:
    try:
        import tkinter as tk
    except Exception:
        print("tkinter non disponibile (installa: sudo apt install python3-tk)")
        return 1
    from tkinter import messagebox as mb

    cfg = C.load_config()
    i18n.set_lang(cfg.get("ui", {}).get("lang"))
    t = i18n.t
    gen.sync_on_start(cfg)

    def ident() -> str:
        return C.call_with_ssid(cfg["identity"].get("callsign"), cfg["identity"].get("ssid"))

    try:
        root = tk.Tk()
    except Exception as e:  # no display
        print(f"Impossibile aprire la GUI (serve un display): {e}")
        return 1

    root.title(t("app.title"))
    root.configure(bg=T.BG)
    root.geometry("1040x780")
    root.minsize(960, 620)

    BTN = dict(relief="flat", bd=0, font=T.SMALL, cursor="hand2",
               highlightthickness=1, highlightbackground=T.FG)

    class _Tooltip:
        def __init__(self, widget, text):
            self.widget = widget
            self.text = text
            self.tip = None
            widget.bind("<Enter>", self._show, add="+")
            widget.bind("<Leave>", self._hide, add="+")

        def _show(self, _ev=None):
            if self.tip or not self.text:
                return
            x = self.widget.winfo_rootx() + 18
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self.tip = tk.Toplevel(self.widget)
            self.tip.wm_overrideredirect(True)
            self.tip.wm_geometry(f"+{x}+{y}")
            tk.Label(self.tip, text=self.text, bg=T.PANEL, fg=T.FG, font=T.SMALL,
                     justify="left", padx=6, pady=3, wraplength=460, relief="flat",
                     highlightthickness=1, highlightbackground=T.ORANGE).pack()

        def _hide(self, _ev=None):
            if self.tip:
                self.tip.destroy()
                self.tip = None

    Tooltip = _Tooltip

    # ---------- header ----------
    hdr = tk.Frame(root, bg=T.BG)
    hdr.pack(fill="x", padx=14, pady=(12, 0))
    title_lbl = tk.Label(hdr, text=f"<> {t('app.title')} <>", bg=T.BG, fg=T.ORANGE, font=T.TITLE)
    title_lbl.pack(side="left")
    ident_lbl = tk.Label(hdr, text=ident(), bg=T.BG, fg=T.FG, font=T.TITLE)
    ident_lbl.pack(side="right")
    tk.Button(hdr, text="ESCI", command=lambda: root.destroy(), bg=T.PANEL, fg=T.RED,
              activebackground=T.RED, activeforeground=T.BG, **BTN).pack(side="right", padx=(0, 10))
    lang_btns = {}
    for _code in ("it", "en", "ru"):
        _lb = tk.Button(hdr, text=_code.upper(), command=lambda c=_code: set_lang(c),
                        bg=T.PANEL, fg=T.FG, activebackground=T.FG, activeforeground=T.BG, **BTN)
        _lb.pack(side="right", padx=(0, 4))
        lang_btns[_code] = _lb
    lang_btns[i18n.current()].configure(fg=T.ORANGE)
    tk.Label(root, text="─" * 138, bg=T.BG, fg=T.BORDER).pack(fill="x")
    strip_lbl = tk.Label(root, text="", bg=T.BG, fg=T.DIM, font=T.SMALL, anchor="w")
    strip_lbl.pack(fill="x", padx=14)

    # ---------- log ----------
    logbox = tk.Text(root, height=8, bg=T.BG, fg=T.FG, font=T.SMALL, relief="flat", bd=0)
    logbox.pack(fill="both", side="bottom", padx=14, pady=(0, 10))
    logbox.configure(state="disabled")

    def log(msg: str) -> None:
        logbox.configure(state="normal")
        logbox.insert("end", f"› {msg}\n")
        try:
            if not logbox.tag_ranges("sel"):
                logbox.see("end")
        except Exception:  # noqa: BLE001
            pass
        logbox.configure(state="disabled")

    def act(fn, *args, **kwargs) -> None:
        def run():
            try:
                res = fn(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                res = f"ERRORE: {e}"
            root.after(0, log, f"{getattr(fn, '__name__', fn)} -> {res}")
            root.after(0, refresh_once)
        threading.Thread(target=run, daemon=True).start()

    def dot(ok: bool) -> str:
        return "●" if ok else "○"

    # ---------- tabs ----------
    tabbar = tk.Frame(root, bg=T.BG)
    tabbar.pack(fill="x", padx=14, pady=(8, 0))
    content = tk.Frame(root, bg=T.BG)
    content.pack(fill="both", expand=True, padx=14, pady=6)
    TABKEY = {"MONITOR": "tabs.monitor", "TOOLS": "tabs.tools",
              "PERIFERICHE": "tabs.peripherals", "CONFIGURAZIONE": "tabs.config"}
    frames = {n: tk.Frame(content, bg=T.BG)
              for n in ("PERIFERICHE", "TOOLS", "MONITOR", "CONFIGURAZIONE")}
    tabbtns = {}

    def show(name: str) -> None:
        for n, fr in frames.items():
            fr.pack_forget()
        frames[name].pack(fill="both", expand=True)
        for n, b in tabbtns.items():
            active = n == name
            b.configure(fg=T.ORANGE if active else T.FG,
                        highlightbackground=T.ORANGE if active else T.BORDER)

    for n in ("PERIFERICHE", "TOOLS", "MONITOR", "CONFIGURAZIONE"):
        b = tk.Button(tabbar, text=t(TABKEY[n]), command=lambda x=n: show(x), bg=T.PANEL, **BTN)
        b.pack(side="left", padx=(0, 6))
        tabbtns[n] = b

    cards: dict[str, tk.Label] = {}

    # ================= TOOLS =================
    tf = frames["TOOLS"]
    cols = tk.Frame(tf, bg=T.BG)
    cols.pack(fill="both", expand=True)
    colL = tk.Frame(cols, bg=T.BG)
    colL.pack(side="left", fill="both", expand=True, padx=(0, 8))
    colR = tk.Frame(cols, bg=T.BG)
    colR.pack(side="left", fill="both", expand=True)
    cur_col = {"p": colL}

    def cat(_parent, title):
        tk.Label(cur_col["p"], text=title, bg=T.BG, fg=T.ORANGE, font=T.SMALL,
                 anchor="w").pack(fill="x", pady=(6, 0))

    def card(_parent, key, text):
        fr = tk.Frame(cur_col["p"], bg=T.PANEL, highlightbackground=T.BORDER,
                      highlightthickness=1)
        fr.pack(fill="x", pady=4)
        lbl = tk.Label(fr, text=text, bg=T.PANEL, fg=T.FG, font=T.MONO, anchor="w")
        lbl.pack(anchor="w", padx=10, pady=(5, 0))
        fr.btnrow = tk.Frame(fr, bg=T.PANEL)          # riga pulsanti sotto l'etichetta
        fr.btnrow.pack(fill="x", padx=6, pady=(0, 5))
        cards[key] = lbl
        return fr

    AVAIL_BTNS: list = []
    IF_BTNS: dict = {"audio": [], "sdr": []}

    def small_btn(parent, text, cmd, fg=T.FG, akey=None):
        row = getattr(parent, "btnrow", parent)
        b = tk.Button(row, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=4, pady=2)
        if akey:
            AVAIL_BTNS.append((b, akey, fg))
        return b

    _avail_n = {"n": 0}

    def _apply_avail(force: bool = False) -> None:
        _avail_n["n"] += 1
        if not force and _avail_n["n"] % 5:
            return
        try:
            from .core import availability as _av, status as _st
            st = _st.collect(cfg)
            acts = _av.actions(cfg, st=st)
            devs = _av.iface_devices(cfg, st=st)
        except Exception:  # noqa: BLE001
            return
        for btn, key, base in AVAIL_BTNS:
            a = acts.get(key)
            if not a:
                continue
            stt = a.get("state", "absent")
            try:
                if stt == "absent":
                    btn.configure(state="disabled", fg=T.DIM, bg=T.PANEL)
                elif stt == "active":
                    btn.configure(state="normal", fg=T.BG, bg=base or T.FG)
                else:
                    btn.configure(state="normal", fg=base, bg=T.PANEL)
            except Exception:  # noqa: BLE001
                pass
        try:
            for kind, tag in (("audio", "AUDIO"), ("sdr", "SDR")):
                d = devs.get(kind) or {}
                inst = d.get("instances") or []
                sel = int(d.get("selected") or 0)
                multi = len(inst) > 1     # selettore solo se più device
                for i, b in enumerate(IF_BTNS.get(kind) or []):
                    if multi and i < len(inst):
                        txt = f"{i + 1}: {inst[i].get('label') or '–'}"
                        if i == sel:
                            b.configure(state="normal", text=txt, fg=T.BG, bg=T.FG)
                        else:
                            b.configure(state="normal", text=txt, fg=T.FG, bg=T.PANEL)
                        if not b.winfo_ismapped():
                            b.pack(side="left", padx=(0, 6))
                    else:
                        if b.winfo_ismapped():
                            b.pack_forget()
        except Exception:  # noqa: BLE001
            pass

    # --- APRS (APRS-IS / RF): igate, beacon RF, digipeat (pallino = toggle config) ---
    cat(tf, "APRS (APRS-IS / RF)")

    def _toggle_aprs(ckey: str) -> str:
        ap = cfg.setdefault("aprs", {})
        ap[ckey] = not bool(ap.get(ckey))
        C.save_config(cfg)
        try:
            root.after(0, lambda: _apply_avail(True))
        except Exception:  # noqa: BLE001
            pass
        return f"APRS {ckey}: {'ON' if ap[ckey] else 'OFF'}"

    fr = card(tf, "aprs", "APRS (richiede Direwolf)")
    small_btn(fr, "DIGIPEAT", lambda: act(_toggle_aprs, "digipeat"), T.FG, "digipeat")
    small_btn(fr, "BEACON RF", lambda: act(_toggle_aprs, "beacon_rf"), T.FG, "beacon_rf")
    small_btn(fr, "IGATE", lambda: act(_toggle_aprs, "enabled"), T.ORANGE, "igate")

    # --- WINLINK ---
    cat(tf, t("cat.winlink"))
    fr = card(tf, "pat", process.TOOL_LABELS.get("pat", "pat"))
    small_btn(fr, t("btn.stop"), lambda: act(process.stop, "pat"), T.ORANGE, "pat_stop")
    small_btn(fr, t("btn.start"), lambda: act(process.start, "pat", cfg), T.FG, "pat")

    def _winlink_do(action: str, **kw) -> str:
        from .core import winlink
        if action == "ics213":
            r = winlink.send_ics213(
                cfg, kw.get("to", ""), subject=kw.get("subject") or "ICS-213",
                message=kw.get("message", ""), from_name=kw.get("from_name", ""),
                attach_form=bool(kw.get("attach")), post=True,
                connect_now=bool(kw.get("connect_now")),
                gateway=kw.get("gateway") or None)
            return ("WINLINK OK " if r["ok"] else "WINLINK FAIL ") + r["detail"]
        r = winlink.connect(cfg, gateway=kw.get("gateway") or None,
                            alias=kw.get("alias") or None, url=kw.get("url") or None)
        return ("WINLINK OK " if r["ok"] else "WINLINK FAIL ") + r["detail"]

    def _pat_connect():
        from tkinter import simpledialog
        wc = cfg.setdefault("winlink", {})
        cur = str(wc.get("gateway") or wc.get("alias") or "telnet")
        v = simpledialog.askstring(
            t("app.title"),
            "PAT CONNECT: nominativo RMS (es. RMCALL) oppure alias (es. telnet):",
            initialvalue=cur)
        if not v:
            return
        v = v.strip()
        if "://" in v:
            act(_winlink_do, "connect", url=v)
        elif any(ch.isdigit() for ch in v) and " " not in v:
            wc["gateway"] = v
            C.save_config(cfg)
            act(_winlink_do, "connect", gateway=v)
        else:
            wc["alias"] = v
            C.save_config(cfg)
            act(_winlink_do, "connect", alias=v)

    def _ics213_dialog():
        wc = cfg.setdefault("winlink", {})
        top = tk.Toplevel(root)
        top.title("ICS-213 (Winlink)")
        top.configure(bg=T.BG)

        def lbl(txt):
            tk.Label(top, text=txt, bg=T.BG, fg=T.DIM, font=T.SMALL,
                     anchor="w").pack(fill="x", padx=8, pady=(6, 0))

        lbl("1. TO — destinatario (es. RMCALL o CALL@winlink.org)")
        e_to = tk.Entry(top, width=56, bg=T.PANEL, fg=T.FG, insertbackground=T.FG)
        e_to.insert(0, str(wc.get("gateway") or ""))
        e_to.pack(padx=8)
        lbl("3. SUBJECT")
        e_sub = tk.Entry(top, width=56, bg=T.PANEL, fg=T.FG, insertbackground=T.FG)
        e_sub.insert(0, "ICS-213")
        e_sub.pack(padx=8)
        lbl("5. MESSAGE")
        e_msg = tk.Text(top, width=56, height=8, bg=T.PANEL, fg=T.FG, insertbackground=T.FG)
        e_msg.pack(padx=8)
        attach = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="allega il file del form (.txt) — più aria, ma form standard",
                       variable=attach, bg=T.BG, fg=T.FG, selectcolor=T.PANEL,
                       activebackground=T.BG, activeforeground=T.FG,
                       highlightthickness=0).pack(anchor="w", padx=8, pady=(6, 0))
        bf = tk.Frame(top, bg=T.BG)
        bf.pack(pady=8)

        def _go(connect_now: bool):
            to, subj = e_to.get().strip(), e_sub.get().strip()
            msg = e_msg.get("1.0", "end").strip()
            top.destroy()
            act(_winlink_do, "ics213", to=to, subject=subj or "ICS-213", message=msg,
                attach=attach.get(), connect_now=connect_now)

        tk.Button(bf, text="OUTBOX", command=lambda: _go(False)).pack(side="left", padx=4)
        tk.Button(bf, text="OUTBOX + CONNECT",
                  command=lambda: _go(True)).pack(side="left", padx=4)
        tk.Button(bf, text="Annulla", command=top.destroy).pack(side="left", padx=4)
        top.grab_set()
        top.wait_window()

    def _pat_web() -> str:
        import webbrowser
        url = "http://127.0.0.1:8080"
        webbrowser.open(url)
        return f"APRI WEB Pat: {url}"

    small_btn(fr, "APRI WEB", lambda: act(_pat_web), T.FG, "pat_web")
    small_btn(fr, "ICS-213", _ics213_dialog, T.FG, "winlink_ics213")

    # --- RETICULUM ---
    cat(tf, t("cat.reticulum"))
    def do_rns_status() -> str:
        from .core import network, reticulum as rnsx, status as st
        sync = rnsx.sync_rnode_ip(cfg)
        txt = st.rns_status_text(cfg)
        ip = network.find_rnode_wifi_ip()
        return f"{txt}\nrnode-wifi-ip={ip or '-'}\nsync: {sync.get('detail', '')}"

    fr = card(tf, "rnsd", process.TOOL_LABELS.get("rnsd", "rnsd"))
    small_btn(fr, t("btn.stop"), lambda: act(process.stop, "rnsd"), T.ORANGE, "rnsd_stop")
    small_btn(fr, t("btn.start"), lambda: act(process.start, "rnsd", cfg), T.FG, "rnsd")
    small_btn(fr, "RNS STATUS", do_rns_status, T.FG, "rnsd")

    from .core import apps as _apps, reticulum as _rns

    def _pick_contact(title: str):
        from tkinter import simpledialog
        names = [c.get("name", "") for c in _rns.contacts(cfg)]
        hint = ("contatti: " + ", ".join(names)) if names else "nessun contatto (usa CONTATTI)"
        s = simpledialog.askstring(t("app.title"), f"{title}\n{hint}\ndestinazione (nome o hash):")
        return _rns.resolve(cfg, s.strip()) if s else None

    def _launch_nomadnet():
        act(_apps.launch, "nomadnet")

    def _launch_rnx():
        from tkinter import simpledialog
        dest = _pick_contact("RNX → destinazione")
        if not dest:
            return
        cmd = (simpledialog.askstring(t("app.title"), "RNX comando (opzionale):") or "").strip()
        act(_apps.launch, "rnx", [dest] + ([cmd] if cmd else []))

    def _launch_rnsh():
        dest = _pick_contact("RNSH → destinazione")
        if dest:
            act(_apps.launch, "rnsh", [dest])

    def _launch_rncp():
        from tkinter import simpledialog
        dest = _pick_contact("RNCP → destinazione")
        if not dest:
            return
        f = (simpledialog.askstring(t("app.title"), "RNCP file da inviare (path):") or "").strip()
        if f:
            act(_apps.launch, "rncp", [f, dest])

    def _contacts_dialog():
        from tkinter import simpledialog
        top = tk.Toplevel(root)
        top.title("Contatti Reticulum")
        top.configure(bg=T.BG)
        lb = tk.Listbox(top, bg=T.PANEL, fg=T.FG, font=T.SMALL, width=70, height=10)
        lb.pack(padx=8, pady=8)

        def refresh():
            lb.delete(0, "end")
            for c in _rns.contacts(cfg):
                lb.insert("end", f"{c.get('name', '')}  {c.get('destination', '')}")

        def add():
            s = simpledialog.askstring(t("app.title"), "Contatto: <nome> <destination hash>", parent=top)
            if not s:
                return
            parts = s.split()
            if len(parts) >= 2:
                _rns.add_contact(cfg, parts[0], parts[1])
                C.save_config(cfg)
                refresh()

        def rm():
            sel = lb.curselection()
            if not sel:
                return
            _rns.remove_contact(cfg, lb.get(sel[0]).split()[0])
            C.save_config(cfg)
            refresh()

        bf = tk.Frame(top, bg=T.BG)
        bf.pack(pady=(0, 8))
        tk.Button(bf, text="Aggiungi", command=add).pack(side="left", padx=4)
        tk.Button(bf, text="Rimuovi", command=rm).pack(side="left", padx=4)
        refresh()

    fr = card(tf, "apps", "App Reticulum")
    small_btn(fr, "CONTATTI", _contacts_dialog)
    small_btn(fr, "RNCP", _launch_rncp, T.FG, "rnsd_apps")
    small_btn(fr, "RNSH", _launch_rnsh, T.FG, "rnsd_apps")
    small_btn(fr, "RNX", _launch_rnx, T.FG, "rnsd_apps")
    small_btn(fr, "NOMADNET", _launch_nomadnet, T.ORANGE, "rnsd_apps")

    # --- APRS CLIENT ---
    cat(tf, t("cat.aprs"))
    fr = card(tf, "yaac", process.TOOL_LABELS.get("yaac", "YAAC"))
    small_btn(fr, t("btn.stop"), lambda: act(process.stop, "yaac"), T.ORANGE, "yaac_stop")
    small_btn(fr, t("btn.start"), lambda: act(process.start, "yaac", cfg), T.FG, "yaac")

    # --- PACKET IP (seconda colonna: PACKET IP, MODI DIGITALI, SDR, EMERGENZA) ---
    cur_col["p"] = colR
    cat(tf, t("cat.packetip"))
    def do_ax25(action: str) -> str:
        from .core import ax25
        r = ax25.up(cfg) if action == "up" else ax25.down(cfg)
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    fr = card(tf, "ax25", "ax0 (packet IP)")
    small_btn(fr, t("btn.down"), lambda: act(do_ax25, "down"), T.ORANGE, "ax25_down")
    small_btn(fr, t("btn.up"), lambda: act(do_ax25, "up"), T.FG, "ax25")

    def do_tc(a: str) -> str:
        return process.start_tncattach(cfg) if a == "up" else f"tncattach fermati: {process.stop_tncattach()}"

    fr = card(tf, "tncattach", "IP via tncattach (tnc0)")
    small_btn(fr, t("btn.down"), lambda: act(do_tc, "down"), T.ORANGE, "tncattach_down")
    small_btn(fr, t("btn.up"), lambda: act(do_tc, "up"), T.FG, "tncattach")

    # --- MODI DIGITALI ---
    cat(tf, "MODI DIGITALI")
    def _launch_app(key: str) -> str:
        from .core import audio, apps
        c = audio.conflict_for(key)
        if c:
            return "STOP: " + c
        r = apps.launch(key)
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    fr = card(tf, "digi", "Modi digitali (soundcard)")
    small_btn(fr, "QSSTV", lambda: act(_launch_app, "qsstv"), T.FG, "qsstv")
    small_btn(fr, "FREEDV", lambda: act(_launch_app, "freedv"), T.FG, "freedv")
    small_btn(fr, "WSJT-X", lambda: act(_launch_app, "wsjtx"), T.FG, "wsjtx")
    small_btn(fr, "JS8CALL", lambda: act(_launch_app, "js8call"), T.FG, "js8call")
    small_btn(fr, "FLMSG", lambda: act(_launch_app, "flmsg"), T.FG, "flmsg")
    small_btn(fr, "FLDIGI", lambda: act(_launch_app, "fldigi"), T.ORANGE, "fldigi")

    def _fldigi_do(action: str, value: str = "") -> str:
        from .core import fldigi
        if action == "mode":
            r = fldigi.set_mode(cfg, value)
        elif action == "freq":
            hz = fldigi.parse_freq(value)
            if not hz:
                return f"frequenza non valida: {value}"
            r = fldigi.set_freq(cfg, hz)
        else:
            r = fldigi.status(cfg)
        return ("FLDIGI OK " if r["ok"] else "FLDIGI FAIL ") + r["detail"]

    def _fldigi_mode():
        from tkinter import simpledialog
        fc = cfg.setdefault("fldigi", {})
        v = simpledialog.askstring(t("app.title"),
                                   "fldigi: modo (es. PSK31, RTTY, CW, OLIVIA)",
                                   initialvalue=str(fc.get("mode") or "PSK31"))
        if not v:
            return
        fc["mode"] = v.strip()
        C.save_config(cfg)
        act(_fldigi_do, "mode", fc["mode"])

    def _fldigi_freq():
        from tkinter import simpledialog
        fc = cfg.setdefault("fldigi", {})
        v = simpledialog.askstring(
            t("app.title"),
            "fldigi: frequenza (Hz | kHz | MHz: es. 14074000, 7074k, 7.074)",
            initialvalue=str(fc.get("freq") or "7.074"))
        if not v:
            return
        fc["freq"] = v.strip()
        C.save_config(cfg)
        act(_fldigi_do, "freq", fc["freq"])

    small_btn(fr, "FLDIGI STATO", lambda: act(_fldigi_do, "status"), T.FG, "fldigi_ctl")
    small_btn(fr, "FLDIGI FREQ", _fldigi_freq, T.FG, "fldigi_ctl")
    small_btn(fr, "FLDIGI MODO", _fldigi_mode, T.FG, "fldigi_ctl")

    # --- SDR ---
    cat(tf, "SDR")
    def _rtl433_start() -> str:
        from .core import sdr
        sd = cfg.get("sdr") or {}
        r = sdr.start_rtl433(host=sd.get("tcp_host") or None, port=sd.get("tcp_port"))
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    def _rtl433_stop() -> str:
        from .core import sdr
        return f"rtl_433 fermati: {sdr.stop_rtl433()}"

    def _dump1090_start() -> str:
        from .core import sdr
        r = sdr.start_dump1090()
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    def _dump1090_stop() -> str:
        from .core import sdr
        return f"dump1090 fermati: {sdr.stop_dump1090()}"

    def _adsb_open() -> str:
        import webbrowser
        from .core import sdr
        r = sdr.start_adsb_client(cfg)
        url = r.get("url") or sdr.TAR1090_URL
        if r.get("ok"):
            webbrowser.open(url)
        return (("ADS-B OK " if r["ok"] else "ADS-B FAIL ") + r["detail"])

    def _adsb_local() -> str:
        import webbrowser
        from .core import sdr
        r = sdr.start_adsb_local(cfg)
        if r.get("ok") and r.get("url"):
            webbrowser.open(r["url"])
        return ("ADS-B 1090 OK " if r["ok"] else "ADS-B 1090 FAIL ") + r["detail"]

    fr = card(tf, "sdr", "SDR (GQRX / rtl_433 / ADS-B)")
    small_btn(fr, "ADS-B 1090", lambda: act(_adsb_local), T.FG, "adsb_local")
    small_btn(fr, "ADS-B", lambda: act(_adsb_open), T.FG, "adsb")
    small_btn(fr, "DUMP1090 STOP", lambda: act(_dump1090_stop), T.ORANGE, "dump1090_stop")
    small_btn(fr, "DUMP1090", lambda: act(_dump1090_start), T.FG, "dump1090")
    small_btn(fr, "RTL433 STOP", lambda: act(_rtl433_stop), T.ORANGE, "rtl433_stop")
    small_btn(fr, "RTL433", lambda: act(_rtl433_start), T.FG, "rtl433")
    small_btn(fr, "GQRX", lambda: act(_launch_app, "gqrx"), T.FG, "gqrx")

    # --- EMERGENZA ---
    cat(tf, "EMERGENZA")
    def _aprs(note=None) -> str:
        from .core import aprs_tx
        r = aprs_tx.position(cfg) if note is None else aprs_tx.sos(cfg, note)
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    fr = card(tf, "emrg", "Emergenza APRS (posizione / SOS)")
    small_btn(fr, "APRS SOS", lambda: act(_aprs, "SOS EMERGENCY"), T.RED)
    small_btn(fr, "APRS POS", lambda: act(_aprs), T.ORANGE)

    # ================= PERIFERICHE =================
    pf = frames["PERIFERICHE"]
    cur = tk.Label(pf, text="", bg=T.BG, fg=T.FG, font=T.MONO, anchor="w")
    cur.pack(fill="x", pady=(2, 6))

    def pgroup(title: str) -> tk.Frame:
        fr = tk.Frame(pf, bg=T.PANEL, highlightbackground=T.BORDER, highlightthickness=1)
        fr.pack(fill="x", pady=3)
        tk.Label(fr, text=title, bg=T.PANEL, fg=T.ORANGE, font=T.SMALL,
                 anchor="w").pack(fill="x", padx=8, pady=(4, 0))
        row = tk.Frame(fr, bg=T.PANEL)
        row.pack(fill="x", padx=6, pady=4)
        return row

    def _select_iface(kind: str, i: int) -> str:
        cfg.setdefault("iface_sel", {})[kind] = int(i)
        C.save_config(cfg)
        try:
            root.after(0, lambda: _apply_avail(True))
        except Exception:  # noqa: BLE001
            pass
        return f"{kind}: istanza {int(i) + 1} selezionata"

    for _kind, _tag in (("audio", "AUDIO"), ("sdr", "SDR")):
        _row = pgroup(f"{_tag} — seleziona il device da usare")
        for _i in range(4):
            _b = tk.Button(_row, text=f"{_tag} {_i + 1}",
                           command=lambda k=_kind, i=_i: act(_select_iface, k, i),
                           bg=T.PANEL, fg=T.FG, activebackground=T.FG, activeforeground=T.BG,
                           **BTN)
            _b.pack(side="left", padx=(0, 6))
            IF_BTNS[_kind].append(_b)

    dw_bar = pgroup("DIREWOLF — modem (usa l'audio selezionato)")
    cards["direwolf"] = tk.Label(dw_bar, text="Direwolf  ○", bg=T.PANEL, fg=T.DIM, font=T.SMALL)
    cards["direwolf"].pack(side="left", padx=(0, 10))

    def dwbtn(text, cmd, fg=T.FG, akey=None):
        b = tk.Button(dw_bar, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=(0, 6))
        if akey:
            AVAIL_BTNS.append((b, akey, fg))
        return b

    dwbtn("DW STOP", lambda: act(process.stop, "direwolf"), T.ORANGE, "dw_stop")
    dwbtn("DW TNC 1200", lambda: act(process.start_direwolf, cfg, "tnc1200"), T.FG, "dw_tnc1200")
    dwbtn("DW 2400", lambda: act(process.start_direwolf, cfg, "2400"), T.FG, "dw_2400")
    dwbtn("DW TNC 2400", lambda: act(process.start_direwolf, cfg, "tnc2400"), T.FG, "dw_tnc2400")
    dwbtn("DW APRS 1200", lambda: act(process.start_direwolf, cfg, "aprs"), T.FG, "dw_aprs")

    pbar2 = pgroup(t("grp.radio"))
    pbar3 = pgroup(t("grp.gps"))
    pbar4 = pgroup(t("grp.net"))
    netlist = tk.Frame(pf, bg=T.BG)
    netlist.pack(fill="x", pady=(2, 6))
    pbar = pgroup(t("grp.test"))

    def pbtn(text, cmd, fg=T.FG, akey=None):
        b = tk.Button(pbar, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=(0, 6))
        if akey:
            AVAIL_BTNS.append((b, akey, fg))
        return b

    detbox = tk.Text(pf, bg=T.PANEL, fg=T.FG, font=T.SMALL, relief="flat", bd=0, height=14)
    detbox.pack(fill="both", expand=True, pady=6)
    detbox.configure(state="disabled")

    def det_write(text: str) -> None:
        detbox.configure(state="normal")
        detbox.delete("1.0", "end")
        detbox.insert("end", text)
        detbox.configure(state="disabled")

    def do_detect() -> None:
        from .core import peripherals
        from .core import detect as det
        info = det.detect()
        lines = peripherals.format_report().splitlines() + ["== AUDIO =="]
        lines += [f"  {c['plughw']:<14} {c['name']} — {c['desc']}" for c in info["audio"]] or ["  (nessuna)"]
        lines += [f"  ADEVICE suggerito: {info.get('adevice_suggested')}"]
        lines += ["== CM108 (GPIO PTT) =="]
        lines += [f"  hid={d['hid']}  {d['plughw']}" for d in info["cm108"]] or ["  (nessun CM108)"]
        dig = info.get("digirig_usb") or []
        lines += ["== DIGIRIG (C-Media 0d8c) =="] + (["  " + u for u in dig] if dig else ["  (nessuno)"])
        tm = info.get("tty_map") or {}
        lines += ["== TTY -> VID:PID =="] + ([f"  {t}  {v or '-'}" for t, v in tm.items()] or ["  (nessuna)"])
        rn = info.get("rnode") or []
        lines += ["== RNODE (Espressif/FTDI/CP210x) =="] + (["  " + t for t in rn] if rn else ["  (nessuno)"])
        gp = info.get("gps") or []
        lines += ["== GPS (u-blox 1546) =="] + (["  " + t for t in gp] if gp else ["  (nessuno)"])
        ur = info.get("udev_rules") or []
        lines += ["== UDEV =="] + (["  " + r for r in ur] if ur else ["  (nessuna regola CM108)"])
        lines += ["== HIDRAW =="] + [f"  {h['dev']} {h['mode']}" for h in info.get("hidraw", [])]
        lines += [f"== gruppo audio: {info.get('audio_group')} =="]
        det_write("\n".join(lines))
        log("rilevamento periferiche aggiornato")

    def do_ptt() -> None:
        def job():
            r = ptt.test_ptt(cfg, seconds=2.0)
            return ("OK" if r["ok"] else "FAIL") + f" {r['method']}: {r['detail']}"
        act(job)

    def do_tone() -> None:
        def job():
            r = ptt.test_tone(cfg, seconds=1.0)
            return ("OK" if r["ok"] else "FAIL") + " " + r["detail"]
        act(job)

    def do_ptt_off() -> None:
        r = ptt.release(cfg)
        log(("PTT OFF OK " if r["ok"] else "PTT OFF FAIL ") + f"{r['method']}: {r['detail']}")

    pbtn(t("btn.detect"), do_detect)
    pbtn(t("btn.ptt_test"), do_ptt, T.ORANGE, "ptt_test")
    pbtn(t("btn.ptt_off"), do_ptt_off, T.ORANGE, "ptt_off")
    pbtn(t("btn.audio_test"), do_tone, T.FG, "tone_test")

    # ---- RNode / Heltec (rnodeconf) ----

    def _rnode(action: str) -> str:
        from .core import rnode
        port = cfg.get("transport", {}).get("serial_port") or "/dev/ttyACM0"
        if action == "info":
            r = rnode.info(port)
        elif action == "config":
            r = rnode.config(port)
        elif action == "tnc":
            r = rnode.tnc_with_params(port, cfg.get("rnode", {}))
        elif action == "normal":
            r = rnode.normal_mode(port)
        elif action == "wifi-on":
            from .core import crypto
            rc = cfg.get("rnode", {})
            r = rnode.wifi(port, "STATION",
                           crypto.decrypt_secret(rc.get("wifi_ssid") or "") or None,
                           crypto.decrypt_secret(rc.get("wifi_psk") or "") or None)
        else:
            r = rnode.wifi(port, "OFF")
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    def _wifi_dialog(ssids: list[str], cur_ssid: str, cur_psk: str):
        from tkinter import ttk
        top = tk.Toplevel(root)
        top.title("RNode WiFi")
        top.configure(bg=T.BG)
        tk.Label(top, text="Rete WiFi (SSID):", bg=T.BG, fg=T.DIM, font=T.SMALL).pack(
            anchor="w", padx=8, pady=(8, 2))
        cb = ttk.Combobox(top, values=ssids, width=36)
        cb.set(cur_ssid or (ssids[0] if ssids else ""))
        cb.pack(padx=8)
        tk.Label(top, text="Password (PSK):", bg=T.BG, fg=T.DIM, font=T.SMALL).pack(
            anchor="w", padx=8, pady=(8, 2))
        pv = tk.StringVar(value=cur_psk)
        tk.Entry(top, textvariable=pv, show="*", width=36).pack(padx=8)
        res: dict = {}

        def _ok():
            res["ssid"] = cb.get().strip()
            res["psk"] = pv.get()
            top.destroy()

        bf = tk.Frame(top, bg=T.BG)
        bf.pack(pady=8)
        tk.Button(bf, text="OK", command=_ok).pack(side="left", padx=4)
        tk.Button(bf, text="Annulla", command=top.destroy).pack(side="left", padx=4)
        top.grab_set()
        top.wait_window()
        return res.get("ssid"), res.get("psk")

    def _wifi_on() -> None:
        from .core import crypto
        from .core import wifi as W
        rc = cfg.setdefault("rnode", {})
        cur_ssid = crypto.decrypt_secret(rc.get("wifi_ssid") or "")
        cur_psk = crypto.decrypt_secret(rc.get("wifi_psk") or "")
        if not cur_ssid or not cur_psk:
            nets = W.wifi_scan()
            ss, pk = _wifi_dialog([n["ssid"] for n in nets], cur_ssid, cur_psk)
            if not ss:
                return
            rc["wifi_ssid"] = ss
            if pk:
                rc["wifi_psk"] = pk
        rc["wifi_ssid"] = crypto.encrypt_secret(rc.get("wifi_ssid") or "")
        rc["wifi_psk"] = crypto.encrypt_secret(rc.get("wifi_psk") or "")
        C.save_config(cfg)
        act(_rnode, "wifi-on")

    def rbtn(text, action, fg=T.FG, akey=None):
        cmd = action if callable(action) else (lambda: act(_rnode, action))
        b = tk.Button(pbar2, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=(0, 6))
        if akey:
            AVAIL_BTNS.append((b, akey, fg))
        return b

    def _tnc_mode() -> None:
        from tkinter import simpledialog
        from .core import rnode as _rn
        rc = cfg.setdefault("rnode", {})
        fields = [("tnc_freq", "Freq Hz"), ("tnc_bw", "BW Hz"), ("tnc_txp", "TX dBm (2-17)"),
                  ("tnc_sf", "SF (7-12)"), ("tnc_cr", "CR (5-8)")]
        changed = False
        for key, lbl in fields:
            cur = str(rc.get(key) or _rn.TNC_DEFAULTS.get(key, ""))
            v = simpledialog.askstring(t("app.title"), f"TNC {lbl}:", initialvalue=cur)
            if v is None:
                return
            v = v.strip()
            if v != cur:
                rc[key] = v
                changed = True
        if changed:
            C.save_config(cfg)
        act(_rnode, "tnc")

    def _rnode_mode(mode: str) -> str:
        """ON/OFF (toggle) di una modalità RNode; le modalità sono esclusive."""
        from .core import crypto, rnode as _rn
        rc = cfg.setdefault("rnode", {})
        cur = str(rc.get("mode") or "").lower()
        port = cfg.get("transport", {}).get("serial_port") or "/dev/ttyACM0"
        on = (cur != mode)
        if not on:
            if mode == "wifi":
                r = _rn.wifi(port, "OFF")
            elif mode == "bt":
                r = _rn.bt_off(port)
            elif mode == "tnc":
                r = _rn.normal_mode(port)
            else:
                r = {"ok": True, "detail": "NORMAL già attivo"}
            rc["mode"] = ""
        else:
            if mode == "tnc":
                r = _rn.tnc_with_params(port, rc)
            elif mode == "normal":
                r = _rn.normal_mode(port)
            elif mode == "wifi":
                ssid = crypto.decrypt_secret(rc.get("wifi_ssid") or "")
                psk = crypto.decrypt_secret(rc.get("wifi_psk") or "")
                if not ssid:
                    return "WiFi non impostato: configura SSID/PSK in CONFIGURAZIONE"
                r = _rn.wifi(port, "STATION", ssid, psk or None)
            else:
                r = _rn.bt_on(port)
            rc["mode"] = mode if r.get("ok") else ""
        C.save_config(cfg)
        try:
            root.after(0, lambda: _apply_avail(True))
        except Exception:  # noqa: BLE001
            pass
        pin = str(rc.get("bt_pin") or "123456")
        extra = f" · BT PIN {pin}" if mode == "bt" else ""
        return (f"RNODE {mode.upper()} {'ON' if on else 'OFF'}: "
                + ("OK " if r["ok"] else "FAIL ") + r["detail"] + extra)

    rbtn("RNODE INFO", "info", T.FG, "rnode_info")
    rbtn("RNODE CFG", "config", T.FG, "rnode_info")
    rbtn("TNC", lambda: act(_rnode_mode, "tnc"), T.FG, "rnode_tnc")
    rbtn("NORMAL", lambda: act(_rnode_mode, "normal"), T.FG, "rnode_normal")
    rbtn("WIFI", lambda: act(_rnode_mode, "wifi"), T.FG, "rnode_wifi")
    rbtn("BT", lambda: act(_rnode_mode, "bt"), T.FG, "rnode_bt")

    # ---- GPS u-blox (gpsd / cgps / xgps) ----

    def _gps(action: str) -> str:
        from .core import gps
        if action == "status":
            st = gps.gpsd_running()
            return f"tty={gps.gps_tty() or '-'}  gpsd=" + (f"attivo ({st['device']})" if st["pids"] else "non attivo")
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

    def gbtn(text, action, fg=T.FG, akey=None):
        b = tk.Button(pbar3, text=text, command=lambda: act(_gps, action), bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=(0, 6))
        if akey:
            AVAIL_BTNS.append((b, akey, fg))
        return b

    gbtn("GPS STATUS", "status")
    gbtn("GPSD", "toggle", T.ORANGE, "gpsd")
    gbtn("XGPS", "xgps", T.ORANGE, "gpsd")

    # ---- RETE (LoRa APRS / ADS-B) ----

    svc_state: dict = {"rows": []}

    def _svc_action(action: str, idx: int) -> str:
        rows = svc_state["rows"]
        if not (0 <= idx < len(rows)):
            return "indice non valido"
        s = rows[idx]
        if action == "web":
            import webbrowser
            port = s.get("web_port") or 80
            url = f"http://{s['host']}:{port}"
            webbrowser.open(url)
            return f"APRI WEB {url}"
        if action == "sdr":
            sd = cfg.setdefault("sdr", {})
            sd["tcp_host"] = s["host"]
            sd["tcp_port"] = int(s.get("port") or 1234)
            C.save_config(cfg)
            return f"SDR via IP attivato: {s['host']}:{sd['tcp_port']} → GQRX/RTL433 in TOOLS"
        if action.startswith("feed"):
            from .core import network
            port = None
            if ":" in action:
                try:
                    port = int(action.split(":", 1)[1])
                except ValueError:
                    port = None
            a_cfg = cfg.get("adsb") or {}
            cur_port = int(a_cfg.get("port") or 0)
            if (a_cfg.get("host") == s["host"]
                    and cur_port == int(port or s.get("port") or 0)):
                a_cfg["host"] = ""
                cfg["adsb"] = a_cfg
                C.save_config(cfg)
                return "feed ADS-B rimosso"
            r = network.register_adsb_feed(cfg, s["host"], port or s.get("port"),
                                           s.get("web_port"))
            C.save_config(cfg)
            return r["detail"]
        if action == "kiss":
            from .core import network
            r = network.register_lora_kiss(cfg, s.get("name") or s["host"], s["host"],
                                           s.get("port"), s.get("web_port"))
            C.save_config(cfg)
            return r["detail"]
        if action == "rns":
            from .core import reticulum
            return reticulum.add_tcp_interface(cfg, s["host"], int(s.get("port") or 4242))["detail"]
        if action == "rnode":
            from .core import reticulum
            return reticulum.set_rnode_tcp(cfg, s["host"], int(s.get("port") or 7633))["detail"]
        if action == "pkt":
            pi = cfg.setdefault("packet_ip", {})
            pi["kiss_host"] = s["host"]
            pi["kiss_port"] = int(s.get("port") or 8001)
            C.save_config(cfg)
            return f"PACKET: KISS {s['host']}:{pi['kiss_port']} impostato"
        return "azione sconosciuta"

    def _net_toggle(i: int) -> None:
        rows = svc_state["rows"]
        if not (0 <= i < len(rows)):
            return
        s = rows[i]
        key = f"{s.get('host')}:{s.get('port')}"
        act_list = cfg.setdefault("net_active", [])
        if key in act_list:
            act_list.remove(key)
        else:
            act_list.append(key)
        C.save_config(cfg)
        root.after(0, lambda: _render_services(rows))

    def _render_services(rows) -> None:
        from .core import network
        svc_state["rows"] = rows
        for w in netlist.winfo_children():
            w.destroy()
        act_list = cfg.setdefault("net_active", [])
        for i, s in enumerate(rows):
            row = tk.Frame(netlist, bg=T.PANEL, highlightbackground=T.BORDER, highlightthickness=1)
            row.pack(fill="x", pady=1)
            key = f"{s.get('host')}:{s.get('port')}"
            on = key in act_list
            tk.Label(row, text=("● " if on else "○ ") + network.service_label(s),
                     bg=T.PANEL, fg=T.FG if on else T.ORANGE,
                     font=T.SMALL, anchor="w").pack(side="left", padx=6)
            tk.Button(row, text="SPEGNI" if on else "ATTIVA",
                      command=lambda i=i: _net_toggle(i),
                      bg=(T.ORANGE if on else T.PANEL), fg=(T.BG if on else T.FG),
                      activebackground=T.FG, activeforeground=T.BG,
                      **BTN).pack(side="right", padx=4, pady=2)
            if not on:
                continue
            kind = str(s.get("kind") or "")
            specs = []
            if kind == "adsb":
                a_cfg = cfg.get("adsb") or {}
                ports = s.get("ports") or ([s.get("port")] if s.get("port") else [30005])
                names = {30003: "30003 SBS", 30005: "30005 Beast"}
                for p in sorted({int(x) for x in ports if x}):
                    specs.append((names.get(p, str(p)), f"feed:{p}"))
            elif kind == "lora-aprs":
                if s.get("web_port"):
                    specs.append(("APRI WEB", "web"))
                specs.append(("KISS APRS", "kiss"))
            elif kind in ("rtl-tcp", "spyserver"):
                specs.append(("ATTIVA SDR IP", "sdr"))
            elif kind == "reticulum-tcp":
                specs.append(("AGGIUNGI RNS", "rns"))
            elif kind == "rnode-wifi":
                specs.append(("AGGIUNGI RNODE", "rnode"))
            elif kind in ("direwolf", "kiss-tnc", "agwpe"):
                specs.append(("PACKET", "pkt"))
            elif s.get("web_port"):
                specs.append(("APRI WEB", "web"))
            for text, act_key in reversed(specs):
                sel = False
                if act_key.startswith("feed:"):
                    try:
                        sel = (cfg.get("adsb", {}).get("host") == s.get("host")
                               and int(cfg.get("adsb", {}).get("port") or 0)
                               == int(act_key.split(":", 1)[1]))
                    except ValueError:
                        sel = False
                tk.Button(row, text=text, command=lambda a=act_key, i=i: act(_svc_action, a, i),
                          bg=(T.ORANGE if sel else T.PANEL), fg=(T.BG if sel else T.FG),
                          activebackground=T.FG, activeforeground=T.BG,
                          **BTN).pack(side="right", padx=4, pady=2)

    def _net_scan() -> str:
        from .core import network
        rows = network.services(cfg)
        try:
            root.after(0, lambda: _render_services(rows))
        except Exception:  # noqa: BLE001
            pass
        if not rows:
            return "nessuna interfaccia radio trovata in rete"
        return "\n".join(network.service_label(s) for s in rows)

    def _add_device() -> None:
        from tkinter import simpledialog
        from .core import network
        s = simpledialog.askstring(
            t("app.title"),
            "Dispositivo: <nome> <lora-aprs|adsb|rnode-wifi|reticulum-tcp|sdr|agwpe|kiss-tnc> "
            "<ip> [porta] [web_port]")
        if not s:
            return
        parts = s.split()
        if len(parts) < 3:
            log("formato: <nome> <lora-aprs|adsb> <ip> [porta] [web_port]")
            return
        name, dtype, host = parts[0], parts[1], parts[2]
        port = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else None
        web = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else None
        network.add_device(cfg, name, dtype, host, port, web)
        C.save_config(cfg)
        log(f"dispositivo salvato: {name} {dtype} {host}")

    def nbtn(text, cmd, fg=T.FG):
        tk.Button(pbar4, text=text, command=cmd, bg=T.PANEL, fg=fg,
                  activebackground=fg, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))

    def _open_web() -> None:
        from tkinter import simpledialog
        import webbrowser
        devs = cfg.get("devices") or []
        d0 = devs[0] if devs else {}
        default = f"{d0.get('host', '')} {d0.get('web_port', 80)}".strip()
        s = simpledialog.askstring(t("app.title"), "Apri web: <ip> [porta]", initialvalue=default)
        if not s:
            return
        parts = s.split()
        host = parts[0]
        port = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 80
        webbrowser.open(f"http://{host}:{port}/")
        log(f"web: http://{host}:{port}/")

    def _staz_collect() -> str:
        from .core import aprs_ingest, locator
        st = aprs_ingest.collect(cfg, kiss_seconds=1.0)
        if not st:
            return "nessuna stazione APRS ricevuta"
        home = locator.origin(cfg)
        out = []
        for s in locator.sort_by_distance(st, home):
            dist = locator.fmt_rel(locator.rel(home, s.get("lat", 0.0), s.get("lon", 0.0)))
            out.append(f"{s['call']} {s['lat']:.4f},{s['lon']:.4f}"
                       + (f" {dist}" if dist else "")
                       + f" [{s.get('source', '')}]")
        return "; ".join(out)

    def _staz_auto() -> str:
        from .core import aprs_ingest
        run = aprs_ingest.auto_status()["running"]
        r = aprs_ingest.stop_auto() if run else aprs_ingest.start_auto(cfg)
        st = aprs_ingest.auto_status()
        return f"{r['detail']} · stazioni={st['stations']} ticks={st['ticks']}"

    nbtn("SCAN RETE", lambda: act(_net_scan))
    nbtn("STAZIONI", lambda: act(_staz_collect))
    nbtn("AUTO STAZ", lambda: act(_staz_auto), T.ORANGE)

    def _open_map() -> str:
        from .core import mapserver
        r = mapserver.open_map(cfg)
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    nbtn("MAPPA", lambda: act(_open_map))
    nbtn("AGGIUNGI DISP", _add_device, T.ORANGE)
    nbtn("APRI WEB", _open_web)

    # --- IMPORTA / CONVERTI MAPPE (PBF → tilemaker, MBTiles, cartelle XYZ) ---
    def _do_import_map(path: str) -> str:
        from .core import tiles
        from .core.config import STATE_DIR

        def _pg(msg) -> None:
            try:
                root.after(0, log, str(msg))
            except Exception:  # noqa: BLE001
                pass

        logp = STATE_DIR / f"tilemaker-{tiles.default_layer_name(path)}.log"
        res = tiles.import_map(cfg, path, log_path=logp, progress=_pg)
        if not res.get("ok"):
            return "FAIL " + str(res.get("detail"))
        nm = res.get("name") or tiles.default_layer_name(res.get("path", ""))
        return (f"OK {res.get('detail')} | layer '{nm}': ricarica la mappa "
                f"(default: packetradio config set map_default_layer {nm})")

    def _import_map_file():
        from tkinter import filedialog
        p = filedialog.askopenfilename(
            title="Importa mappa (OSM PBF o MBTiles)",
            filetypes=[("Mappa OSM PBF", "*.osm.pbf *.pbf"), ("MBTiles", "*.mbtiles"),
                       ("Tutti i file", "*")])
        if p:
            act(_do_import_map, p)

    def _import_map_dir():
        from tkinter import filedialog
        d = filedialog.askdirectory(title="Importa cartella di tile {z}/{x}/{y}.png")
        if d:
            act(_do_import_map, d)

    nbtn("IMP. CARTELLA", _import_map_dir, T.ORANGE)
    nbtn("IMPORTA MAPPA", _import_map_file, T.ORANGE)

    # ================= MONITOR =================
    mf = frames["MONITOR"]
    mbar = tk.Frame(mf, bg=T.BG)
    mbar.pack(fill="x", pady=2)
    montxt = tk.Text(mf, bg=T.PANEL, fg=T.FG, font=T.SMALL, relief="flat", bd=0, wrap="none")
    montxt.pack(fill="both", expand=True, pady=4)
    montxt.tag_configure("rx", foreground=T.FG)
    montxt.tag_configure("tx", foreground=T.ORANGE)
    montxt.tag_configure("err", foreground=T.RED)
    montxt.tag_configure("info", foreground=T.DIM)
    montxt.tag_configure("sel", background="#123014")
    mon_state = {"paused": False, "tail": None, "src": "direwolf"}

    def mon_clear() -> None:
        montxt.delete("1.0", "end")
        if mon_state["tail"] is not None:
            try:
                mon_state["tail"].last_lines(0)   # riallinea a EOF: le vecchie righe non tornano
            except Exception:  # noqa: BLE001
                pass

    def mon_toggle() -> None:
        mon_state["paused"] = not mon_state["paused"]
        log("monitor " + ("IN PAUSA" if mon_state["paused"] else "live"))

    def set_mon_src(src: str) -> None:
        mon_state["src"] = src
        mon_state["tail"] = None
        mon_clear()
        log(f"monitor sorgente: {src}")

    tk.Button(mbar, text=t("btn.pause"), command=mon_toggle, bg=T.PANEL, fg=T.ORANGE,
              activebackground=T.ORANGE, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))
    tk.Button(mbar, text=t("btn.clear"), command=mon_clear, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))
    for _src in ("direwolf", "pat", "rnsd"):
        tk.Button(mbar, text=_src.upper(), command=lambda s=_src: set_mon_src(s), bg=T.PANEL,
                  fg=T.FG, activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 4))

    def mon_select(event) -> None:
        ln = montxt.index(f"@{event.x},{event.y}").split(".")[0]
        montxt.tag_remove("sel", "1.0", "end")
        montxt.tag_add("sel", f"{ln}.0", f"{ln}.end")
        montxt.see(f"{ln}.0")

    montxt.bind("<Button-1>", mon_select)

    def _mon_add(line: str) -> None:
        kind = monitor.classify(line)
        montxt.insert("end", line + "\n", kind)
        if int(montxt.index("end-1c").split(".")[0]) > 800:
            montxt.delete("1.0", "100.0")
        try:
            if not montxt.tag_ranges("sel"):
                montxt.see("end")
        except Exception:  # noqa: BLE001
            pass

    def mon_poll() -> None:
        try:
            if not mon_state["paused"]:
                if mon_state["tail"] is None:
                    mon_state["tail"] = monitor.LogTail(monitor.sources().get(mon_state["src"]))
                    for line in mon_state["tail"].last_lines(200):
                        _mon_add(line)
                else:
                    for line in mon_state["tail"].read_new():
                        _mon_add(line)
        finally:
            root.after(700, mon_poll)

    # ================= CONFIGURAZIONE =================
    cf = frames["CONFIGURAZIONE"]
    vars: dict[str, tk.Variable] = {}
    FIELD_KEYS: list[str] = []
    BOOL_LIST: list[str] = []
    OPTIONS = {
        "audio.modem": ["1200", "2400", "9600"],
        "audio.ptt": ["CM108", "HAMLIB"],
        "transport.mode": ["direwolf", "serial-tnc", "rnode", "heltec"],
        "winlink.engine": ["agwpe", "linux", "serial-tnc"],
    }
    from .core import crypto as _crypto
    SECRET_KEYS = {"rnode.wifi_ssid", "rnode.wifi_psk"}
    MASK_KEYS = {"rnode.wifi_psk"}
    SECTIONS = [
        ("sec.identita", [
            ("f", "identity.callsign", "f.identity.callsign"),
            ("f", "identity.ssid", "f.identity.ssid"),
            ("f", "identity.callsign_aprs", "f.identity.callsign_aprs"),
            ("f", "identity.locator", "f.identity.locator"),
            ("f", "identity.lat", "f.identity.lat"),
            ("f", "identity.lon", "f.identity.lon"),
            ("f", "identity.aprs_passcode", "f.identity.aprs_passcode"),
        ]),
        ("sec.audio", [
            ("f", "audio.device", "f.audio.device"),
            ("f", "audio.modem", "f.audio.modem"),
            ("f", "audio.channels", "f.audio.channels"),
            ("f", "audio.ptt", "f.audio.ptt"),
            ("f", "audio.ptt_hid", "f.audio.ptt_hid"),
        ]),
        ("sec.trasporto", [
            ("f", "transport.mode", "f.transport.mode"),
            ("f", "transport.serial_port", "f.transport.serial_port"),
            ("f", "transport.serial_baud", "f.transport.serial_baud"),
            ("f", "transport.rnode_host", "f.transport.rnode_host"),
            ("f", "transport.rnode_port", "f.transport.rnode_port"),
        ]),
        ("sec.interfacce", [
            ("b", "interfaces.audio", "f.interfaces.audio"),
            ("b", "interfaces.rnode", "f.interfaces.rnode"),
            ("b", "interfaces.gps", "f.interfaces.gps"),
            ("b", "interfaces.sdr", "f.interfaces.sdr"),
        ]),
        ("sec.rnode", [
            ("f", "rnode.wifi_mode", "f.rnode.wifi_mode"),
            ("f", "rnode.wifi_ssid", "f.rnode.wifi_ssid"),
            ("f", "rnode.wifi_psk", "f.rnode.wifi_psk"),
            ("f", "rnode.tnc_freq", "f.rnode.tnc_freq"),
            ("f", "rnode.tnc_bw", "f.rnode.tnc_bw"),
            ("f", "rnode.tnc_txp", "f.rnode.tnc_txp"),
            ("f", "rnode.tnc_sf", "f.rnode.tnc_sf"),
            ("f", "rnode.tnc_cr", "f.rnode.tnc_cr"),
            ("f", "rnode.bt_pin", "f.rnode.bt_pin"),
        ]),
        ("sec.aprs", [
            ("b", "aprs.enabled", "config.aprs_enabled"),
            ("f", "aprs.igserver", "f.aprs.igserver"),
            ("f", "aprs.lat", "f.aprs.lat"),
            ("f", "aprs.lon", "f.aprs.lon"),
            ("f", "aprs.comment", "f.aprs.comment"),
            ("b", "aprs.beacon_rf", "f.aprs.beacon_rf"),
            ("b", "aprs.digipeat", "f.aprs.digipeat"),
        ]),
        ("sec.packet_ip", [
            ("b", "packet_ip.enabled", "f.packet_ip.enabled"),
            ("f", "packet_ip.ip", "f.packet_ip.ip"),
            ("f", "packet_ip.subnet", "f.packet_ip.subnet"),
            ("f", "packet_ip.ssid", "f.packet_ip.ssid"),
            ("f", "packet_ip.freq_mhz", "f.packet_ip.freq_mhz"),
            ("f", "packet_ip.baud", "f.packet_ip.baud"),
            ("f", "packet_ip.peer_ip", "f.packet_ip.peer_ip"),
            ("f", "packet_ip.peer_callsign", "f.packet_ip.peer_callsign"),
            ("f", "packet_ip.kiss_mode", "f.packet_ip.kiss_mode"),
            ("f", "packet_ip.kiss_host", "f.packet_ip.kiss_host"),
            ("f", "packet_ip.kiss_port", "f.packet_ip.kiss_port"),
            ("f", "packet_ip.txdelay", "f.packet_ip.txdelay"),
            ("f", "packet_ip.txtail", "f.packet_ip.txtail"),
            ("f", "packet_ip.persist", "f.packet_ip.persist"),
            ("f", "packet_ip.slottime", "f.packet_ip.slottime"),
            ("f", "packet_ip.filter_multicast", "f.packet_ip.filter_multicast"),
        ]),
        ("sec.winlink", [
            ("b", "winlink.enabled", "f.winlink.enabled"),
            ("b", "winlink.listen_ax25", "config.winlink_listen_ax25"),
            ("f", "winlink.ssid", "f.winlink.ssid"),
            ("f", "winlink.engine", "f.winlink.engine"),
            ("f", "winlink.agwpe_addr", "f.winlink.agwpe_addr"),
            ("f", "winlink.password", "f.winlink.password"),
            ("f", "winlink.gateway", "f.winlink.gateway"),
            ("f", "winlink.alias", "f.winlink.alias"),
        ]),
        ("sec.fldigi", [
            ("f", "fldigi.rpc_host", "f.fldigi.rpc_host"),
            ("f", "fldigi.rpc_port", "f.fldigi.rpc_port"),
            ("f", "fldigi.mode", "f.fldigi.mode"),
            ("f", "fldigi.freq", "f.fldigi.freq"),
        ]),
        ("sec.reticulum", [
            ("b", "reticulum.enabled", "config.reticulum_enabled"),
            ("f", "reticulum.kiss_speed", "f.reticulum.kiss_speed"),
        ]),
        ("sec.generale", [
            ("f", "ui.theme", "f.ui.theme"),
            ("f", "map_port", "f.map_port"),
        ]),
    ]
    def _active_summary() -> str:
        return (f"ATTIVO · transport={cfg['transport'].get('mode')} · "
                f"APRS={'on' if cfg['aprs'].get('enabled') else 'off'} · "
                f"Winlink={'on' if cfg['winlink'].get('enabled') else 'off'} · "
                f"Reticulum={'on' if cfg['reticulum'].get('enabled') else 'off'}")

    act_lbl = tk.Label(cf, text=_active_summary(), bg=T.BG, fg=T.ORANGE, font=T.SMALL, anchor="w")
    act_lbl.pack(fill="x", pady=(0, 4))
    cf_box = tk.Frame(cf, bg=T.BG)
    cf_box.pack(fill="both", expand=True)
    canvas = tk.Canvas(cf_box, bg=T.BG, highlightthickness=0)
    vbar = tk.Scrollbar(cf_box, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=vbar.set)
    vbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    grid = tk.Frame(canvas, bg=T.BG)
    _win = canvas.create_window((0, 0), window=grid, anchor="nw")

    def _on_grid_configure(_e=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_configure(e):
        canvas.itemconfigure(_win, width=e.width)

    grid.bind("<Configure>", _on_grid_configure)
    canvas.bind("<Configure>", _on_canvas_configure)

    def _wheel(units):
        if frames["CONFIGURAZIONE"].winfo_ismapped():
            canvas.yview_scroll(units, "units")

    canvas.bind_all("<Button-4>", lambda e: _wheel(-1))
    canvas.bind_all("<Button-5>", lambda e: _wheel(1))
    canvas.bind_all("<MouseWheel>", lambda e: _wheel(-1 if e.delta > 0 else 1))

    field_labels = []
    section_headers = []
    bool_checks = []
    row = 0
    for sec_key, items in SECTIONS:
        sh = tk.Label(grid, text=t(sec_key), bg=T.BG, fg=T.ORANGE, font=T.MONO, anchor="w")
        sh.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 2))
        section_headers.append((sh, sec_key))
        row += 1
        for kind, key, ikey in items:
            if kind == "b":
                bvar = tk.BooleanVar(value=bool(C.get(cfg, key)))
                vars[key] = bvar
                BOOL_LIST.append(key)
                ck = tk.Checkbutton(grid, text=t(ikey), variable=bvar, bg=T.BG, fg=T.FG,
                                    selectcolor=T.PANEL, activebackground=T.BG, activeforeground=T.FG,
                                    font=T.SMALL, highlightthickness=0)
                ck.grid(row=row, column=0, columnspan=2, sticky="w", padx=16)
                if i18n.has(ikey + ".hint"):
                    Tooltip(ck, t(ikey + ".hint"))
                bool_checks.append((ck, ikey))
                row += 1
                continue
            fl = tk.Label(grid, text=t(ikey), bg=T.BG, fg=T.DIM, font=T.SMALL, anchor="w", width=24)
            fl.grid(row=row, column=0, sticky="w", pady=2)
            field_labels.append((fl, ikey))
            FIELD_KEYS.append(key)
            val = C.get(cfg, key)
            if key in SECRET_KEYS:
                val = _crypto.decrypt_secret(str(val or ""))
            var = tk.StringVar(value="" if val is None else str(val))
            vars[key] = var
            if key in OPTIONS:
                w = tk.OptionMenu(grid, var, *OPTIONS[key])
                w.configure(bg=T.PANEL, fg=T.FG, activebackground=T.FG, activeforeground=T.BG,
                            relief="flat", highlightthickness=1, highlightbackground=T.BORDER,
                            font=T.SMALL, width=16)
            else:
                w = tk.Entry(grid, textvariable=var, bg=T.PANEL, fg=T.FG, insertbackground=T.FG,
                             relief="flat", font=T.SMALL, width=34,
                             show=("*" if key in MASK_KEYS else ""),
                             highlightthickness=1, highlightbackground=T.BORDER)
            w.grid(row=row, column=1, sticky="w", pady=2)
            row += 1

    # Parametri RNode letti da ~/.reticulum/config (default prima di attivare)
    try:
        from .core import reticulum as _rns
        _rp = _rns.rnode_params()
        _txt = ("Reticulum RNodeInterface (~/.reticulum/config): "
                f"frequency {_rp.get('frequency') or '-'} · bandwidth {_rp.get('bandwidth') or '-'} · "
                f"txpower {_rp.get('txpower') or '-'} · sf {_rp.get('spreadingfactor') or '-'} · "
                f"cr {_rp.get('codingrate') or '-'} · port {_rp.get('port') or '-'} · "
                f"enabled {_rp.get('enabled') or '-'}")
        _nl = tk.Label(grid, text=_txt, bg=T.BG, fg=T.ORANGE, font=T.SMALL,
                       anchor="w", justify="left", wraplength=820)
        _nl.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 2))
        row += 1
    except Exception:  # noqa: BLE001
        pass

    cbar = tk.Frame(cf, bg=T.BG)
    cbar.pack(fill="x", pady=8)

    def save_cfg() -> None:
        for key in FIELD_KEYS:
            v = vars[key].get()
            if key in SECRET_KEYS:
                v = _crypto.encrypt_secret(str(v or ""))
            C.set_value(cfg, key, v)
        for key in BOOL_LIST:
            C.set_value(cfg, key, bool(vars[key].get()))
        C.save_config(cfg)
        ident_lbl.configure(text=ident())
        try:
            act_lbl.configure(text=_active_summary())
        except Exception:  # noqa: BLE001
            pass
        log("configurazione salvata in " + str(C.CONFIG_PATH))

    def do_gen(overwrite: bool = False) -> str:
        res = gen.generate_all(cfg, overwrite=overwrite)
        return "; ".join(f"{st} {p.name}" for p, st in res)

    def apply_gen() -> None:
        save_cfg()
        if not mb.askyesno(t("app.title"), t("ask.overwrite")):
            return

        def job() -> str:
            res = gen.generate_all(cfg, overwrite=True)
            msg = "; ".join(f"{st} {p.name}" for p, st in res)
            if process.is_running("pat"):
                process.stop("pat")
                try:
                    process.start("pat", cfg)
                    msg += " | Pat riavviato"
                except Exception as e:  # noqa: BLE001
                    msg += f" | Pat restart ERRORE {e}"
            return msg

        act(job)

    def import_cfg() -> None:
        from .core import importer
        importer.import_into(cfg)
        C.save_config(cfg)
        for key in FIELD_KEYS:
            v = C.get(cfg, key)
            vars[key].set("" if v is None else str(v))
        for key in BOOL_LIST:
            vars[key].set(bool(C.get(cfg, key)))
        ident_lbl.configure(text=ident())
        log("importati i valori dai file esistenti nel profilo")

    tk.Button(cbar, text=t("btn.save"), command=save_cfg, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))
    tk.Button(cbar, text=t("btn.save_gen"), command=apply_gen,
              bg=T.PANEL, fg=T.ORANGE, activebackground=T.ORANGE, activeforeground=T.BG,
              **BTN).pack(side="left", padx=(0, 6))
    tk.Button(cbar, text=t("btn.import"), command=import_cfg, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))

    def set_lang(code: str) -> None:
        code = i18n.set_lang(code)
        C.set_value(cfg, "ui.lang", code)
        C.save_config(cfg)
        root.title(t("app.title"))
        title_lbl.configure(text=f"<> {t('app.title')} <>")
        for n, b in tabbtns.items():
            b.configure(text=t(TABKEY[n]))
        for lbl, key in field_labels:
            lbl.configure(text=t(key))
        for ck, key in bool_checks:
            ck.configure(text=t(key))
        for sh, key in section_headers:
            sh.configure(text=t(key))
        for c, lb in lang_btns.items():
            lb.configure(fg=T.ORANGE if c == code else T.FG)
        log(f"lingua impostata: {code} ({i18n.LANGUAGES.get(code, code)})")

    # ---------- refresh ----------
    def refresh_once() -> None:
        st = status.collect(cfg)
        dw, pat, ax = st["direwolf"], st["pat"], st["ax25"]
        cards["direwolf"].config(
            text=f"Direwolf  {dot(dw['running'])}  AGWPE:{dot(dw['agwpe'])}  KISS:{dot(dw['kiss'])}",
            fg=T.FG if dw["running"] else T.DIM)
        cards["pat"].config(
            text=f"Pat  {dot(pat['running'])}  http:{dot(pat['http'])}  {pat['listener'] or ''}",
            fg=T.FG if pat["running"] else T.DIM)
        cards["rnsd"].config(text=f"rnsd  {dot(st['rnsd']['running'])}",
                             fg=T.FG if st["rnsd"]["running"] else T.DIM)
        cards["yaac"].config(text=f"YAAC  {dot(st['yaac']['running'])}",
                             fg=T.FG if st["yaac"]["running"] else T.DIM)
        cards["ax25"].config(text=f"ax0  {dot(ax['present'])}  {ax['addr']}",
                             fg=T.FG if ax["present"] else T.DIM)
        try:
            from .core import availability as _av
            h = _av.hw_cached()
            mk = _av.mark
            strip_lbl.configure(text=(
                f"tnc0 {mk(bool(dw['running']), st['tncattach']['present'])}  "
                f"gpsd {mk(h['gps'], st['gpsd']['running'])}  "
                f"rtl433 {mk(h['sdr'], st['rtl433']['running'])}  "
                f"dump1090 {mk(h['sdr'], st['dump1090']['running'])}   "
                "(● attivo · ○ disponibile · – assente)"))
        except Exception:  # noqa: BLE001
            pass
        _apply_avail()
        try:
            from .core import availability as _av2
            _devs = _av2.iface_devices(cfg, st=st)
            _names = " · ".join(
                f"{k}=" + (" ; ".join(i.get('label') or '?' for i in (_devs.get(k) or {}).get('instances') or []) or "assente")
                for k in ("audio", "rnode", "gps", "sdr"))
        except Exception:  # noqa: BLE001
            _names = ""
        cur.configure(
            text=f"scheda: {cfg['audio'].get('device')}   modem: {cfg['audio'].get('modem')}   "
                 f"PTT: {cfg['audio'].get('ptt')} {cfg['audio'].get('ptt_hid','')}   "
                 f"trasporto: {cfg['transport'].get('mode')}"
                 + (f"   |   {_names}" if _names else ""))

    def refresh() -> None:
        try:
            refresh_once()
        finally:
            root.after(1500, refresh)

    show("PERIFERICHE")
    do_detect()
    refresh_once()
    log("packetRadio Control pronto.")
    root.after(700, mon_poll)
    root.after(1500, refresh)
    root.mainloop()
    return 0