"""GUI desktop (Tkinter) di packetRadio Control — tema cyber scuro neon."""
from __future__ import annotations

import threading

from . import theme as T
from .core import config as C
from .core import gen, process, status


def main() -> int:
    try:
        import tkinter as tk
    except Exception:
        print("tkinter non disponibile (installa: sudo apt install python3-tk)")
        return 1

    cfg = C.load_config()
    ident = C.call_with_ssid(cfg["identity"].get("callsign"), cfg["identity"].get("ssid"))

    try:
        root = tk.Tk()
    except Exception as e:  # no display
        print(f"Impossibile aprire la GUI (serve un display): {e}")
        return 1

    root.title("packetRadio CONTROL")
    root.configure(bg=T.BG)
    root.geometry("1000x720")
    root.minsize(900, 560)

    # ---------- header ----------
    hdr = tk.Frame(root, bg=T.BG)
    hdr.pack(fill="x", padx=14, pady=(12, 0))
    tk.Label(hdr, text="<> packetRadio CONTROL <>", bg=T.BG, fg=T.ORANGE, font=T.TITLE).pack(side="left")
    tk.Label(hdr, text=ident, bg=T.BG, fg=T.FG, font=T.TITLE).pack(side="right")
    tk.Label(root, text="─" * 130, bg=T.BG, fg=T.BORDER).pack(fill="x")

    # ---------- log (in fondo) ----------
    logbox = tk.Text(root, height=8, bg=T.BG, fg=T.FG, insertbackground=T.FG,
                     font=T.SMALL, relief="flat", bd=0, wrap="word")
    logbox.pack(fill="both", side="bottom", padx=14, pady=(0, 10))
    logbox.configure(state="disabled")

    def log(msg: str) -> None:
        logbox.configure(state="normal")
        logbox.insert("end", f"› {msg}\n")
        logbox.see("end")
        logbox.configure(state="disabled")

    # ---------- cards ----------
    body = tk.Frame(root, bg=T.BG)
    body.pack(fill="both", expand=True, padx=14, pady=6)
    cards: dict[str, tk.Label] = {}

    def add_card(key: str, text: str, with_buttons: bool = True) -> tk.Label:
        f = tk.Frame(body, bg=T.PANEL, highlightbackground=T.BORDER, highlightthickness=1)
        f.pack(fill="x", pady=4)
        lbl = tk.Label(f, text=text, bg=T.PANEL, fg=T.FG, font=T.MONO, anchor="w")
        lbl.pack(side="left", padx=12, pady=7)
        cards[key] = lbl
        if with_buttons:
            btn = dict(bg=T.PANEL, fg=T.FG, activebackground=T.FG, activeforeground=T.BG,
                       relief="flat", bd=0, font=T.SMALL, cursor="hand2",
                       highlightthickness=1, highlightbackground=T.FG)
            tk.Button(f, text="START", command=lambda k=key: act(process.start, k, cfg), **btn).pack(side="right", padx=(4, 10))
            tk.Button(f, text="STOP", command=lambda k=key: act(process.stop, k),
                      **{**btn, "fg": T.ORANGE, "highlightbackground": T.ORANGE}).pack(side="right", padx=4)
        return lbl

    for key in process.TOOL_KEYS:
        add_card(key, f"{process.TOOL_LABELS.get(key, key)}")
    add_card("ax25", "ax0 (packet IP)", with_buttons=False)

    # ---------- azioni globali ----------
    bar = tk.Frame(body, bg=T.BG)
    bar.pack(fill="x", pady=(10, 4))
    btn = dict(bg=T.PANEL, fg=T.ORANGE, activebackground=T.ORANGE, activeforeground=T.BG,
               relief="flat", bd=0, font=T.MONO, cursor="hand2", padx=10, pady=6,
               highlightthickness=1, highlightbackground=T.ORANGE)
    tk.Button(bar, text="GENERA CONFIG", command=lambda: act(_gen), **btn).pack(side="left")
    tk.Button(bar, text="APRI PAT (browser)", command=lambda: _open_pat(), **btn).pack(side="left", padx=8)

    def _gen() -> str:
        res = gen.generate_all(cfg)
        return "; ".join(f"{'scritto' if ch else 'ok'} {p.name}" for p, ch in res)

    def _open_pat() -> None:
        import webbrowser
        webbrowser.open("http://localhost:8080")
        log("apertura http://localhost:8080")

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

    def refresh_once() -> None:
        st = status.collect(cfg)
        dw, pat, ax = st["direwolf"], st["pat"], st["ax25"]
        cards["direwolf"].config(
            text=f"Direwolf  {dot(dw['running'])}  AGWPE:{dot(dw['agwpe'])}  KISS:{dot(dw['kiss'])}",
            fg=T.FG if dw["running"] else T.DIM)
        cards["pat"].config(
            text=f"Pat       {dot(pat['running'])}  http:{dot(pat['http'])}  {pat['listener'] or ''}",
            fg=T.FG if pat["running"] else T.DIM)
        cards["rnsd"].config(text=f"rnsd      {dot(st['rnsd']['running'])}",
                             fg=T.FG if st["rnsd"]["running"] else T.DIM)
        cards["yaac"].config(text=f"YAAC      {dot(st['yaac']['running'])}",
                             fg=T.FG if st["yaac"]["running"] else T.DIM)
        cards["ax25"].config(text=f"ax0       {dot(ax['present'])}  {ax['addr']}",
                             fg=T.FG if ax["present"] else T.DIM)

    def refresh() -> None:
        try:
            refresh_once()
        finally:
            root.after(1500, refresh)

    log("packetRadio Control pronto.")
    refresh_once()
    root.after(1500, refresh)
    root.mainloop()
    return 0
