"""TUI (Textual) di packetRadio Control — stile cyber; gira anche su Termux."""
from __future__ import annotations

from .core import config as C
from .core import gen, hardware, process, ptt, status


def onoff(b: bool) -> str:
    return "●" if b else "○"


def _missing() -> int:
    print("Serve la libreria 'textual':")
    print("  pipx install textual")
    print("  # oppure:  python3 -m pip install --user textual")
    return 1


def main() -> int:
    try:
        from textual import on
        from textual.app import App, ComposeResult
        from textual.containers import Horizontal
        from textual.widgets import Button, Footer, Header, RichLog, Static
    except Exception:
        return _missing()

    class RadioApp(App):
        CSS = """
        Screen { background: #050505; color: #00ff9c; }
        #title { color: #ff7a00; text-style: bold; padding: 1 1 0 1; }
        #sub { color: #37503a; padding: 0 1 1 1; }
        .row { height: 3; }
        .st { width: 46; padding: 0 1; border: round #123014; }
        Button { min-width: 10; margin: 0 1; background: #0b0f0b; color: #00ff9c; border: round #00ff9c; }
        #log { height: 1fr; border: round #123014; margin: 1 1 0 1; background: #050505; }
        """
        BINDINGS = [("q", "quit", "Quit"), ("r", "refresh", "Refresh"), ("g", "gen", "Genera config")]

        def __init__(self, cfg: dict):
            super().__init__()
            self.cfg = cfg

        def compose(self) -> ComposeResult:
            ident = C.call_with_ssid(self.cfg["identity"].get("callsign"), self.cfg["identity"].get("ssid"))
            yield Header(show_clock=True)
            yield Static(f"<> packetRadio CONTROL <>   {ident}", id="title")
            yield Static("[q] esci  [r] aggiorna  [g] rigenera config", id="sub")
            for key in process.TOOL_KEYS:
                with Horizontal(classes="row"):
                    yield Static("...", id=f"st-{key}", classes="st")
                    yield Button("Start", id=f"start-{key}")
                    yield Button("Stop", id=f"stop-{key}")
            with Horizontal(classes="row"):
                yield Static("...", id="st-ax25", classes="st")
            with Horizontal(classes="row"):
                yield Button("DW 1200", id="dw-aprs")
                yield Button("DW 2400", id="dw-2400")
                yield Button("PTT TEST", id="ptt")
                yield Button("PTT OFF", id="ptt-off")
                yield Button("PERIF", id="periph")
            yield RichLog(id="log", markup=False)
            yield Footer()

        def on_mount(self) -> None:
            self.log_line("packetRadio Control pronto.")
            self.refresh_status()
            self.set_interval(1.5, self.refresh_status)

        def log_line(self, msg: str) -> None:
            try:
                self.query_one("#log", RichLog).write(msg)
            except Exception:
                pass

        def refresh_status(self) -> None:
            st = status.collect(self.cfg)
            dw, pat, ax = st["direwolf"], st["pat"], st["ax25"]
            vals = {
                "direwolf": f"Direwolf {onoff(dw['running'])}  AGWPE:{onoff(dw['agwpe'])}  KISS:{onoff(dw['kiss'])}",
                "pat": f"Pat      {onoff(pat['running'])}  http:{onoff(pat['http'])}",
                "rnsd": f"rnsd     {onoff(st['rnsd']['running'])}",
                "yaac": f"YAAC     {onoff(st['yaac']['running'])}",
                "ax25": f"ax0      {onoff(ax['present'])}  {ax['addr'] or ''}",
            }
            for key, text in vals.items():
                try:
                    self.query_one(f"#st-{key}", Static).update(text)
                except Exception:
                    pass

        @on(Button.Pressed)
        def handle_pressed(self, event) -> None:
            bid = event.button.id or ""
            if bid == "dw-aprs":
                try:
                    self.log_line("direwolf[aprs 1200]: " + process.start_direwolf(self.cfg, "aprs"))
                except Exception as e:  # noqa: BLE001
                    self.log_line(f"direwolf[aprs]: ERRORE {e}")
            elif bid == "dw-2400":
                try:
                    self.log_line("direwolf[2400]: " + process.start_direwolf(self.cfg, "2400"))
                except Exception as e:  # noqa: BLE001
                    self.log_line(f"direwolf[2400]: ERRORE {e}")
            elif bid == "ptt":
                r = ptt.test_ptt(self.cfg, seconds=2.0)
                self.log_line(("PTT OK " if r["ok"] else "PTT FAIL ") + f"{r['method']}: {r['detail']}")
            elif bid == "ptt-off":
                r = ptt.release(self.cfg)
                self.log_line(("PTT OFF OK " if r["ok"] else "PTT OFF FAIL ") + f"{r['method']}: {r['detail']}")
            elif bid == "periph":
                info = hardware.detect_all()
                self.log_line("audio: " + ", ".join(c["plughw"] for c in info["audio"]))
                self.log_line("cm108: " + (", ".join(d["hid"] for d in info["cm108"]) or "-"))
                self.log_line("seriali: " + (", ".join(info["serial"]) or "-"))
                self.log_line("usb: " + "; ".join(info["usb"]))
            elif bid.startswith("start-"):
                tool = bid[len("start-"):]
                try:
                    self.log_line(f"start {tool}: {process.start(tool, self.cfg)}")
                except Exception as e:  # noqa: BLE001
                    self.log_line(f"start {tool}: ERRORE {e}")
            elif bid.startswith("stop-"):
                tool = bid[len("stop-"):]
                self.log_line(f"stop {tool}: fermati {process.stop(tool)}")
            self.refresh_status()

        def action_refresh(self) -> None:
            self.refresh_status()
            self.log_line("stato aggiornato")

        def action_gen(self) -> None:
            for path, changed in gen.generate_all(self.cfg):
                self.log_line(f"{'scritto' if changed else 'invariato'} {path}")

    RadioApp(C.load_config()).run()
    return 0
