"""GUI desktop (Tkinter) di packetRadio Control — tema cyber, 3 sezioni:
TOOLS (avvia/ferma) · PERIFERICHE (rileva + test PTT/audio) · CONFIGURAZIONE.
"""
from __future__ import annotations

import threading

from . import theme as T
from .core import config as C
from .core import gen, hardware, monitor, process, ptt, status


def main() -> int:
    try:
        import tkinter as tk
    except Exception:
        print("tkinter non disponibile (installa: sudo apt install python3-tk)")
        return 1

    cfg = C.load_config()

    def ident() -> str:
        return C.call_with_ssid(cfg["identity"].get("callsign"), cfg["identity"].get("ssid"))

    try:
        root = tk.Tk()
    except Exception as e:  # no display
        print(f"Impossibile aprire la GUI (serve un display): {e}")
        return 1

    root.title("packetRadio CONTROL")
    root.configure(bg=T.BG)
    root.geometry("1040x780")
    root.minsize(960, 620)

    BTN = dict(relief="flat", bd=0, font=T.SMALL, cursor="hand2",
               highlightthickness=1, highlightbackground=T.FG)

    # ---------- header ----------
    hdr = tk.Frame(root, bg=T.BG)
    hdr.pack(fill="x", padx=14, pady=(12, 0))
    tk.Label(hdr, text="<> packetRadio CONTROL <>", bg=T.BG, fg=T.ORANGE, font=T.TITLE).pack(side="left")
    ident_lbl = tk.Label(hdr, text=ident(), bg=T.BG, fg=T.FG, font=T.TITLE)
    ident_lbl.pack(side="right")
    tk.Label(root, text="─" * 138, bg=T.BG, fg=T.BORDER).pack(fill="x")

    # ---------- log ----------
    logbox = tk.Text(root, height=8, bg=T.BG, fg=T.FG, font=T.SMALL, relief="flat", bd=0)
    logbox.pack(fill="both", side="bottom", padx=14, pady=(0, 10))
    logbox.configure(state="disabled")

    def log(msg: str) -> None:
        logbox.configure(state="normal")
        logbox.insert("end", f"› {msg}\n")
        logbox.see("end")
        logbox.configure(state="disabled")

    def act(fn, *args) -> None:
        def run():
            try:
                res = fn(*args)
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
    frames = {n: tk.Frame(content, bg=T.BG)
              for n in ("MONITOR", "TOOLS", "PERIFERICHE", "CONFIGURAZIONE")}
    tabbtns = {}

    def show(name: str) -> None:
        for n, fr in frames.items():
            fr.pack_forget()
        frames[name].pack(fill="both", expand=True)
        for n, b in tabbtns.items():
            active = n == name
            b.configure(fg=T.ORANGE if active else T.FG,
                        highlightbackground=T.ORANGE if active else T.BORDER)

    for n in ("MONITOR", "TOOLS", "PERIFERICHE", "CONFIGURAZIONE"):
        b = tk.Button(tabbar, text=n, command=lambda x=n: show(x), bg=T.PANEL, **BTN)
        b.pack(side="left", padx=(0, 6))
        tabbtns[n] = b

    cards: dict[str, tk.Label] = {}

    # ================= TOOLS =================
    tf = frames["TOOLS"]

    def card(parent, key, text):
        fr = tk.Frame(parent, bg=T.PANEL, highlightbackground=T.BORDER, highlightthickness=1)
        fr.pack(fill="x", pady=4)
        lbl = tk.Label(fr, text=text, bg=T.PANEL, fg=T.FG, font=T.MONO, anchor="w")
        lbl.pack(side="left", padx=12, pady=7)
        cards[key] = lbl
        return fr

    def small_btn(parent, text, cmd, fg=T.FG):
        b = tk.Button(parent, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="right", padx=4, pady=4)
        return b

    fr = card(tf, "direwolf", "Direwolf")
    small_btn(fr, "STOP", lambda: act(process.stop, "direwolf"), T.ORANGE)
    small_btn(fr, "PACKET 2400", lambda: act(process.start_direwolf, cfg, "2400"))
    small_btn(fr, "APRS 1200", lambda: act(process.start_direwolf, cfg, "aprs"))

    for key in ("pat", "rnsd", "yaac"):
        fr = card(tf, key, process.TOOL_LABELS.get(key, key))
        small_btn(fr, "STOP", lambda k=key: act(process.stop, k), T.ORANGE)
        small_btn(fr, "START", lambda k=key: act(process.start, k, cfg))

    def do_ax25(action: str) -> str:
        from .core import ax25
        r = ax25.up() if action == "up" else ax25.down()
        return ("OK " if r["ok"] else "FAIL ") + r["detail"]

    fr = card(tf, "ax25", "ax0 (packet IP)")
    small_btn(fr, "DOWN", lambda: act(do_ax25, "down"), T.ORANGE)
    small_btn(fr, "UP", lambda: act(do_ax25, "up"))

    # ================= PERIFERICHE =================
    pf = frames["PERIFERICHE"]
    cur = tk.Label(pf, text="", bg=T.BG, fg=T.FG, font=T.MONO, anchor="w")
    cur.pack(fill="x", pady=(2, 6))
    pbar = tk.Frame(pf, bg=T.BG)
    pbar.pack(fill="x", pady=4)

    def pbtn(text, cmd, fg=T.FG):
        b = tk.Button(pbar, text=text, command=cmd, bg=T.PANEL, fg=fg,
                      activebackground=fg, activeforeground=T.BG, **BTN)
        b.pack(side="left", padx=(0, 6))
        return b

    detbox = tk.Text(pf, bg=T.PANEL, fg=T.FG, font=T.SMALL, relief="flat", bd=0, height=18)
    detbox.pack(fill="both", expand=True, pady=6)
    detbox.configure(state="disabled")

    def det_write(text: str) -> None:
        detbox.configure(state="normal")
        detbox.delete("1.0", "end")
        detbox.insert("end", text)
        detbox.configure(state="disabled")

    def do_detect() -> None:
        info = hardware.detect_all()
        lines = ["== AUDIO =="]
        lines += [f"  {c['plughw']:<14} {c['name']} — {c['desc']}" for c in info["audio"]] or ["  (nessuna)"]
        lines += ["== CM108 (GPIO PTT) =="]
        lines += [f"  hid={d['hid']}  {d['plughw']}" for d in info["cm108"]] or ["  (nessun CM108)"]
        lines += ["== SERIALI ==", "  " + (", ".join(info["serial"]) or "(nessuna)")]
        lines += ["== USB (radio/TNC) =="] + ["  " + u for u in info["usb"]]
        lines += [f"== gruppo audio: {info['audio_group']} =="]
        lines += ["== STRUMENTI ==",
                  "  " + "  ".join(f"{k}={'OK' if v else '-'}" for k, v in info["tools"].items())]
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

    pbtn("RILEVA", do_detect)
    pbtn("TEST PTT (2s)", do_ptt, T.ORANGE)
    pbtn("PTT OFF", do_ptt_off, T.ORANGE)
    pbtn("TEST AUDIO (1s)", do_tone)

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
    mon_state = {"paused": False, "tail": None}

    def mon_clear() -> None:
        montxt.delete("1.0", "end")

    def mon_toggle() -> None:
        mon_state["paused"] = not mon_state["paused"]
        log("monitor " + ("IN PAUSA" if mon_state["paused"] else "live"))

    tk.Button(mbar, text="PAUSA/RIPRENDI", command=mon_toggle, bg=T.PANEL, fg=T.ORANGE,
              activebackground=T.ORANGE, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))
    tk.Button(mbar, text="CLEAR", command=mon_clear, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))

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
        montxt.see("end")

    def mon_poll() -> None:
        try:
            if not mon_state["paused"]:
                if mon_state["tail"] is None:
                    mon_state["tail"] = monitor.LogTail()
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
    BOOLS = ("aprs.enabled", "winlink.listen_ax25", "reticulum.enabled")
    OPTIONS = {
        "audio.modem": ["1200", "2400", "9600"],
        "audio.ptt": ["CM108", "HAMLIB"],
        "transport.mode": ["direwolf", "serial-tnc", "rnode", "heltec"],
        "winlink.engine": ["agwpe", "linux", "serial-tnc"],
    }
    FIELDS = [
        ("identity.callsign", "Nominativo"), ("identity.ssid", "SSID"),
        ("identity.locator", "Locator"), ("identity.aprs_passcode", "Passcode APRS"),
        ("audio.device", "Scheda audio (ADEVICE)"), ("audio.modem", "Modem (baud)"),
        ("audio.ptt", "PTT"), ("audio.ptt_hid", "PTT hidraw (opz.)"),
        ("transport.mode", "Trasporto"), ("packet_ip.ip", "IP nodo"),
        ("packet_ip.subnet", "Subnet"), ("packet_ip.ssid", "SSID AX.25"),
        ("packet_ip.peer_ip", "IP peer"), ("packet_ip.peer_callsign", "Callsign peer"),
        ("winlink.engine", "Pat engine"), ("winlink.agwpe_addr", "AGWPE addr"),
    ]
    grid = tk.Frame(cf, bg=T.BG)
    grid.pack(fill="x", pady=4)
    for row, (key, label) in enumerate(FIELDS):
        tk.Label(grid, text=label, bg=T.BG, fg=T.DIM, font=T.SMALL, anchor="w",
                 width=24).grid(row=row, column=0, sticky="w", pady=2)
        val = C.get(cfg, key)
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
                         highlightthickness=1, highlightbackground=T.BORDER)
        w.grid(row=row, column=1, sticky="w", pady=2)

    row = len(FIELDS)
    for key in BOOLS:
        bvar = tk.BooleanVar(value=bool(C.get(cfg, key)))
        vars[key] = bvar
        tk.Checkbutton(grid, text=key, variable=bvar, bg=T.BG, fg=T.FG, selectcolor=T.PANEL,
                       activebackground=T.BG, activeforeground=T.FG, font=T.SMALL,
                       highlightthickness=0).grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1

    cbar = tk.Frame(cf, bg=T.BG)
    cbar.pack(fill="x", pady=8)

    def save_cfg() -> None:
        for key, _ in FIELDS:
            C.set_value(cfg, key, vars[key].get())
        for key in BOOLS:
            C.set_value(cfg, key, bool(vars[key].get()))
        C.save_config(cfg)
        ident_lbl.configure(text=ident())
        log("configurazione salvata in " + str(C.CONFIG_PATH))

    def do_gen() -> str:
        res = gen.generate_all(cfg)
        return "; ".join(f"{st} {p.name}" for p, st in res)

    def import_cfg() -> None:
        from .core import importer
        importer.import_into(cfg)
        C.save_config(cfg)
        for key, _ in FIELDS:
            v = C.get(cfg, key)
            vars[key].set("" if v is None else str(v))
        for key in BOOLS:
            vars[key].set(bool(C.get(cfg, key)))
        ident_lbl.configure(text=ident())
        log("importati i valori dai file esistenti nel profilo")

    tk.Button(cbar, text="SALVA CONFIG", command=save_cfg, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))
    tk.Button(cbar, text="SALVA & RIGENERA", command=lambda: (save_cfg(), act(do_gen)),
              bg=T.PANEL, fg=T.ORANGE, activebackground=T.ORANGE, activeforeground=T.BG,
              **BTN).pack(side="left", padx=(0, 6))
    tk.Button(cbar, text="IMPORTA DAI FILE", command=import_cfg, bg=T.PANEL, fg=T.FG,
              activebackground=T.FG, activeforeground=T.BG, **BTN).pack(side="left", padx=(0, 6))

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
        cur.configure(
            text=f"scheda: {cfg['audio'].get('device')}   modem: {cfg['audio'].get('modem')}   "
                 f"PTT: {cfg['audio'].get('ptt')} {cfg['audio'].get('ptt_hid','')}   "
                 f"trasporto: {cfg['transport'].get('mode')}")

    def refresh() -> None:
        try:
            refresh_once()
        finally:
            root.after(1500, refresh)

    show("MONITOR")
    do_detect()
    refresh_once()
    log("packetRadio Control pronto.")
    root.after(700, mon_poll)
    root.after(1500, refresh)
    root.mainloop()
    return 0