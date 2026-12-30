"""CLI di packetRadio Control (backend comune a TUI e GUI)."""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser

from .core import config as C
from .core import gen, process, status


def _ok(b: bool) -> str:
    return "[OK]" if b else "[--]"


def cmd_status(args, cfg) -> int:
    st = status.collect(cfg)
    if args.json:
        print(json.dumps(st, indent=2))
        return 0
    print(f"packetRadio Control — {st['identity']}")
    dw, pat, ax, rns, ya = st["direwolf"], st["pat"], st["ax25"], st["rnsd"], st["yaac"]
    print(f"  {_ok(dw['running'])} direwolf  pid={dw['pids'] or '-'}  "
          f"AGWPE:8000={_ok(dw['agwpe'])}  KISS:8001={_ok(dw['kiss'])}")
    for m in dw["modem"]:
        print(f"        {m}")
    if dw["aprs_is"]:
        print(f"        APRS-IS: {dw['aprs_is']}")
    print(f"  {_ok(pat['running'])} pat       http:8080={_ok(pat['http'])}  listener={pat['listener'] or '-'}")
    print(f"  {_ok(ax['present'])} ax25      {ax['addr'] or 'assente'}")
    print(f"  {_ok(rns['running'])} rnsd      pid={rns['pids'] or '-'}")
    print(f"  {_ok(ya['running'])} yaac      pid={ya['pids'] or '-'}")
    return 0


def cmd_config(args, cfg) -> int:
    if args.config_cmd == "path":
        print(C.CONFIG_PATH)
    elif args.config_cmd == "init":
        p = C.save_config(cfg)
        print(f"scritto {p}")
    elif args.config_cmd == "show":
        print(json.dumps(cfg, indent=2))
    elif args.config_cmd == "get":
        print(json.dumps(C.get(cfg, args.key)))
    elif args.config_cmd == "set":
        C.set_value(cfg, args.key, args.value)
        p = C.save_config(cfg)
        print(f"{args.key} = {C.get(cfg, args.key)!r}  ({p})")
    return 0


def cmd_gen(args, cfg) -> int:
    res = gen.generate_all(cfg)
    for path, changed in res:
        print(f"  {'scritto' if changed else 'invariato'}  {path}")
    return 0


def cmd_start(args, cfg) -> int:
    print(f"{args.tool}: {process.start(args.tool, cfg)}")
    return 0


def cmd_stop(args, cfg) -> int:
    n = process.stop(args.tool)
    print(f"{args.tool}: fermati {n} processo/i")
    return 0


def cmd_tools(args, cfg) -> int:
    for key in process.TOOL_KEYS:
        print(f"  {key:10s} {process.TOOL_LABELS.get(key, '')}  "
              f"{'ATTIVO' if process.is_running(key) else '-'}")
    return 0


def cmd_up(args, cfg) -> int:
    print(f"direwolf: {process.start_direwolf(cfg)}")
    for tool in cfg.get("tools", {}).get("autostart", []):
        if tool != "direwolf" and tool in process.TOOL_KEYS:
            try:
                print(f"{tool}: {process.start(tool, cfg)}")
            except RuntimeError as e:
                print(f"{tool}: {e}")
    return 0


def cmd_down(args, cfg) -> int:
    for tool in ("yaac", "pat", "rnsd", "direwolf"):
        n = process.stop(tool)
        if n:
            print(f"{tool}: fermati {n}")
    return 0


def cmd_open(args, cfg) -> int:
    if args.tool == "pat":
        webbrowser.open("http://localhost:8080")
    else:
        print("apri con il tuo desktop: usa 'start' per avviarlo")
    return 0


def cmd_tui(args, cfg) -> int:
    from . import tui
    return tui.main()


def cmd_gui(args, cfg) -> int:
    from . import gui
    return gui.main()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="packetradio", description="packetRadio Control — dashboard e gestione del toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("status", help="stato di tutti i componenti")
    sp.add_argument("--json", action="store_true")

    sp = sub.add_parser("config", help="gestisci il profilo centralizzato")
    csub = sp.add_subparsers(dest="config_cmd", required=True)
    csub.add_parser("path"); csub.add_parser("init"); csub.add_parser("show")
    cg = csub.add_parser("get"); cg.add_argument("key")
    cs = csub.add_parser("set"); cs.add_argument("key"); cs.add_argument("value")

    sub.add_parser("gen", help="rigenera i config personali dal profilo")
    sub.add_parser("tools", help="elenco tool e stato")
    sub.add_parser("up", help="avvia direwolf (+ autostart)")
    sub.add_parser("down", help="ferma tutti i tool")

    for name in ("start", "stop", "open"):
        sp = sub.add_parser(name, help=f"{name} un tool")
        sp.add_argument("tool", choices=process.TOOL_KEYS + (["pat"] if name == "open" else []))

    sub.add_parser("tui", help="avvia la TUI (Textual)")
    sub.add_parser("gui", help="avvia la GUI desktop (Tkinter)")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    cfg = C.load_config()
    handlers = {
        "status": cmd_status, "config": cmd_config, "gen": cmd_gen,
        "start": cmd_start, "stop": cmd_stop, "tools": cmd_tools,
        "up": cmd_up, "down": cmd_down, "open": cmd_open,
        "tui": cmd_tui, "gui": cmd_gui,
    }
    return handlers[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
