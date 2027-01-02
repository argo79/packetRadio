"""CLI di packetRadio Control (backend comune a TUI e GUI)."""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser

from .core import config as C
from .core import gen, hardware, process, ptt, status
from pathlib import Path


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
    if getattr(args, "dry_run", False):
        import difflib
        diffs = gen.generate_all(cfg, dry_run=True)
        any_diff = False
        for p, (old, new) in diffs.items():
            if old == new:
                continue
            any_diff = True
            d = difflib.unified_diff(old.splitlines(), new.splitlines(),
                                     fromfile=f"a/{p.name}", tofile=f"b/{p.name}", lineterm="")
            print("\n".join(d))
        if not any_diff:
            print("nessuna differenza: i file sono gia' allineati al profilo")
        return 0
    res = gen.generate_all(cfg, overwrite=getattr(args, "overwrite", False))
    for path, status in res:
        print(f"  {status:16s} {path}")
    if any(st.startswith("saltato") for _, st in res):
        print("  (file esistenti NON sovrascritti; usa '--overwrite' per rigenerarli)")
    return 0


def cmd_import(args, cfg) -> int:
    from .core import importer
    importer.import_into(cfg)
    p = C.save_config(cfg)
    ident = cfg.get("identity", {})
    print(f"profilo aggiornato dai file esistenti -> {p}")
    print(f"  callsign={ident.get('callsign')}  passcode={ident.get('aprs_passcode')}  "
          f"locator={ident.get('locator')}  callsign_aprs={ident.get('callsign_aprs')}")
    print(f"  audio={cfg['audio'].get('device')}  modem={cfg['audio'].get('modem')}  "
          f"ptt={cfg['audio'].get('ptt')}")
    return 0


def cmd_start(args, cfg) -> int:
    mode = getattr(args, "mode", None)
    if args.tool == "direwolf" and mode:
        print(f"direwolf [{mode}]: {process.start_direwolf(cfg, mode)}")
    else:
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
    gen.sync_on_start(cfg)
    prof = getattr(args, "profile", None)
    if prof:
        profiles = cfg.get("profiles") or {}
        items = profiles.get(prof)
        if items is None:
            print("profili disponibili:", ", ".join(profiles))
            return 2
        for item in items:
            try:
                if item.startswith("direwolf:"):
                    mode = item.split(":", 1)[1]
                    print(f"direwolf[{mode}]: {process.start_direwolf(cfg, mode)}")
                elif item == "ax25":
                    from .core import ax25
                    print("ax25:", ax25.up().get("detail", ""))
                else:
                    print(f"{item}: {process.start(item, cfg)}")
            except Exception as e:  # noqa: BLE001
                print(f"{item}: {e}")
        return 0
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


def cmd_peripherals(args, cfg) -> int:
    info = hardware.detect_all()
    print("== audio ==")
    for c in info["audio"]:
        print(f"  {c['plughw']}  {c['name']} — {c['desc']}")
    if not info["audio"]:
        print("  (nessuna scheda)")
    print("== cm108 (GPIO PTT) ==")
    for d in info["cm108"]:
        print(f"  hid={d['hid']}  {d['plughw']}")
    if not info["cm108"]:
        print("  (nessun CM108)")
    print("== seriali ==")
    print("  " + (", ".join(info["serial"]) or "(nessuna)"))
    print("== usb (radio/TNC) ==")
    for u in info["usb"]:
        print("  " + u)
    print(f"== gruppo audio: {info['audio_group']} ==")
    print("== strumenti ==")
    print("  " + "  ".join(f"{k}={'OK' if v else '-'}" for k, v in info["tools"].items()))
    return 0


def cmd_ptt(args, cfg) -> int:
    res = ptt.test_ptt(cfg, seconds=args.seconds)
    print(("OK   " if res["ok"] else "FAIL ") + f"[{res['method']}] {res['detail']}")
    return 0 if res["ok"] else 1


def cmd_logs(args, cfg) -> int:
    from .core import monitor
    srcs = monitor.sources()
    if getattr(args, "all", False):
        n = args.lines or 20
        for name, p in srcs.items():
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for ln in lines[-n:]:
                print(f"[{name}] {ln}")
        return 0
    name = args.tool or "direwolf"
    if name not in srcs:
        print("sorgenti disponibili:", ", ".join(srcs))
        return 2
    p = srcs[name]
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        print(f"log non trovato: {p}")
        return 1
    print("\n".join(lines[-(args.lines or 40):]))
    return 0


def cmd_rnode(args, cfg) -> int:
    from .core import crypto, rnode, wifi
    port = args.port or cfg.get("transport", {}).get("serial_port")
    if not port:
        print("porta seriale non impostata (transport.serial_port o --port)")
        return 2
    a = args.action
    if a == "wifi-scan":
        nets = wifi.wifi_scan()
        if not nets:
            print("nessuna rete WiFi trovata (serve nmcli/iw)")
            return 1
        for n in nets:
            print(f"{n['ssid']}  [{n['security']}]")
        return 0
    if a == "info":
        r = rnode.info(port)
    elif a == "config":
        r = rnode.config(port)
    elif a == "tnc":
        rc = dict(cfg.get("rnode", {}))
        for k, v in (("tnc_freq", args.freq), ("tnc_bw", args.bw), ("tnc_txp", args.txp),
                     ("tnc_sf", args.sf), ("tnc_cr", args.cr)):
            if v:
                rc[k] = v
        r = rnode.tnc_with_params(port, rc)
    elif a == "normal":
        r = rnode.normal_mode(port)
    elif a == "wifi-on":
        rc = cfg.setdefault("rnode", {})
        ssid = args.ssid or crypto.decrypt_secret(rc.get("wifi_ssid") or "")
        psk = args.psk or crypto.decrypt_secret(rc.get("wifi_psk") or "")
        if args.ssid or args.psk:
            rc["wifi_ssid"] = crypto.encrypt_secret(ssid)
            rc["wifi_psk"] = crypto.encrypt_secret(psk)
            C.save_config(cfg)
        r = rnode.wifi(port, "STATION", ssid or None, psk or None)
    elif a == "wifi-off":
        r = rnode.wifi(port, "OFF")
    elif a == "bt-on":
        r = rnode.bt_on(port)
    elif a == "bt-off":
        r = rnode.bt_off(port)
    elif a == "bt-pair":
        r = rnode.bt_pair(port)
    elif a == "eeprom-backup":
        r = rnode.eeprom_backup(port)
    elif a == "update":
        r = rnode.firmware_update(port)
    else:
        print("azione sconosciuta")
        return 2
    print(("OK   " if r["ok"] else "FAIL ") + r["detail"])
    return 0 if r["ok"] else 1


def cmd_contacts(args, cfg) -> int:
    from .core import reticulum as rns
    if args.action == "list":
        cs = rns.contacts(cfg)
        if not cs:
            print("nessun contatto (aggiungi: packetradio contacts add <nome> <destination>)")
            return 0
        for c in cs:
            print(f"  {str(c.get('name', '')).ljust(16)} {c.get('destination')}")
        return 0
    if args.action == "add":
        if not (args.name and args.destination):
            print("uso: packetradio contacts add <nome> <destination-hash>")
            return 2
        rns.add_contact(cfg, args.name, args.destination)
        C.save_config(cfg)
        print(f"contatto '{args.name}' salvato")
        return 0
    if args.action == "rm":
        if not args.name:
            print("uso: packetradio contacts rm <nome>")
            return 2
        rns.remove_contact(cfg, args.name)
        C.save_config(cfg)
        print(f"contatto '{args.name}' rimosso")
        return 0
    return 2


def cmd_rnsync(args, cfg) -> int:
    from .core import reticulum as rns
    r = rns.sync_rnode_ip(cfg, dry_run=getattr(args, "dry_run", False))
    print(("OK   " if r["ok"] else "FAIL ") + r.get("detail", ""))
    return 0 if r["ok"] else 1


def cmd_check(args, cfg) -> int:
    from .core import check as chk
    probs = chk.check(cfg)
    if not probs:
        print("OK: configurazione valida")
        return 0
    print("PROBLEMI:")
    for p in probs:
        print("  - " + p)
    return 1


def cmd_detect(args, cfg) -> int:
    from .core import peripherals
    print(peripherals.format_report())
    print()
    from .core import detect as det
    d = det.detect()
    print("== AUDIO ==")
    for c in d["audio"]:
        print(f"  {c['plughw']}  {c['name']} — {c['desc']}")
    print(f"  ADEVICE suggerito: {d['adevice_suggested']}")
    print("== DIGIRIG (C-Media 0d8c) ==")
    for u in d["digirig_usb"]:
        print("  " + u)
    if not d["digirig_usb"]:
        print("  (nessuno)")
    print("== CM108 GPIO ==")
    for c in d["cm108"]:
        print(f"  {c['hid']}  {c['plughw']}")
    print("== UDEV ==")
    for r in d["udev_rules"]:
        print("  " + r)
    if not d["udev_rules"]:
        print("  (nessuna regola udev CM108)")
    print("== HIDRAW ==")
    for h in d["hidraw"]:
        print(f"  {h['dev']}  {h['mode']}")
    print(f"== gruppo audio: {d['audio_group']} ==")
    print("== RNODE (Espressif/FTDI/CP210x) ==")
    for t in d.get("rnode", []):
        print("  " + t)
    if not d.get("rnode"):
        print("  (nessun RNode rilevato)")
    print("== GPS (u-blox 1546) ==")
    for t in d.get("gps", []):
        print("  " + t)
    if not d.get("gps"):
        print("  (nessun GPS rilevato)")
    return 0


def cmd_gps(args, cfg) -> int:
    from .core import gps
    a = args.action
    if a == "status":
        st = gps.gpsd_running()
        print(f"GPS u-blox tty : {gps.gps_tty() or 'non trovato'}")
        print(f"gpsd           : {'attivo: ' + st['device'] if st['pids'] else 'non attivo'}")
        print(f"porta 2947     : {'OPEN' if gps.gpsd_port_open() else '-'}")
        return 0
    if a == "start":
        r = gps.start()
    elif a == "stop":
        r = gps.stop()
    elif a == "restart":
        r = gps.restart()
    elif a == "fix":
        r = gps.fix()
    elif a == "cgps":
        r = gps.open_cgps()
    else:
        r = gps.open_xgps()
    print(("OK   " if r["ok"] else "FAIL ") + r["detail"])
    return 0 if r["ok"] else 1


def cmd_net(args, cfg) -> int:
    from .core import network
    res = network.net_all(cfg)          # configurati + rilevati (scan)
    if not res:
        print("nessun dispositivo in rete (configurati o rilevati)")
        return 0
    print(f"{len(res)} interfacce radio:")
    for r in res:
        print("  " + network.fmt_device(r))
    return 0


def cmd_scan(args, cfg) -> int:
    from .core import network
    net = args.subnet or network.local_subnet()
    print(f"scansione {net or '?'} (KISS :8001, AGWPE :8000, SDR :1234/:5555, "
          "ADS-B :30003/:30005, RNode :7633, Reticulum :4242) ...")
    res = network.scan(args.subnet)
    if not res:
        print("nessun dispositivo trovato")
        return 0
    for r in res:
        title = network.http_title(r["host"], r["web_port"]) if r.get("web_port") else ""
        print(f"  {r['host']:<15} {r['type']:<10} porte: {', '.join(map(str, r['ports']))}"
              + (f"  web: {title}" if title else ""))
    return 0


def cmd_adsb_connector(args, cfg) -> int:
    """Collega il readsb locale (tar1090) al feed ADS-B remoto: `--net-connector` in /etc/default/readsb."""
    from .core import sdr
    a = (cfg or {}).get("adsb") or {}
    host = args.host or a.get("host")
    if not host:
        print("nessun feed ADS-B in config: passa l'host "
              "(`packetradio adsb-connector <host> [porta]`) o usa SCAN RETE → USO FEED")
        return 2
    port = int(args.port or a.get("port") or 30005)
    proto = args.proto or sdr._adsb_proto(port, a.get("protocol"))
    print(f"collego readsb locale al feed {host}:{port} ({proto}) — serve sudo …")
    r = sdr.apply_adsb_connector(host, port, proto, interactive=True)
    print(("[OK] " if r.get("ok") else "[--] ") + str(r.get("detail")))
    if r.get("ok"):
        print(f"viewer: {sdr.TAR1090_URL}")
    return 0 if r.get("ok") else 1


def cmd_adsb_loc(args, cfg) -> int:
    """Posiziona readsb (e quindi tar1090) sulle coordinate/QRA del config."""
    from .core import sdr
    ll = sdr.adsb_location(cfg)
    if ll:
        print(f"posizione dal config: {ll[0]:.4f}, {ll[1]:.4f} "
              f"(QRA {((cfg.get('identity') or {}).get('locator') or '-')})")
    r = sdr.apply_adsb_location(cfg, interactive=True)
    print(("[OK] " if r.get("ok") else "[--] ") + str(r.get("detail")))
    return 0 if r.get("ok") else 1


def cmd_adsb_perms(args, cfg) -> int:
    """Ripara i permessi del dongle SDR per readsb.service (utente `readsb` in plugdev)."""
    from .core import sdr
    print(f"utente servizio readsb: {sdr.adsb_service_user() or '?'} — applico regola udev "
          "+ gruppo plugdev (serve sudo) …")
    r = sdr.adsb_perms_fix(interactive=True)
    print(("[OK] " if r.get("ok") else "[--] ") + str(r.get("detail")))
    return 0 if r.get("ok") else 1


def cmd_device(args, cfg) -> int:
    from .core import network
    a = args.action
    if a == "list":
        for d in (cfg.get("devices") or []):
            print(f"  {d.get('name')}  type={d.get('type')}  {d.get('host')}:{d.get('port')}  web={d.get('web_port')}")
        return 0
    if a == "add":
        if not (args.name and args.dtype and args.host):
            print("uso: packetradio device add <nome> "
                  "<lora-aprs|adsb|rnode-wifi|reticulum-tcp|sdr|spyserver|agwpe|kiss-tnc|direwolf> "
                  "<host> [--port P] [--web-port W]")
            return 2
        devs = network.add_device(cfg, args.name, args.dtype, args.host, args.port, args.web_port)
        C.save_config(cfg)
        print(f"dispositivo '{args.name}' salvato (tot {len(devs)})")
        return 0
    if a == "rm":
        if not args.name:
            print("uso: packetradio device rm <nome>")
            return 2
        devs = network.remove_device(cfg, args.name)
        C.save_config(cfg)
        print(f"rimosso '{args.name}' (restano {len(devs)})")
        return 0
    return 0


def cmd_map(args, cfg) -> int:
    import webbrowser
    from .core import aprs_ingest, mapserver, tiles
    action = getattr(args, "action", None) or "serve"
    if action == "layers":
        ls = tiles.layers_info(cfg)
        if not ls:
            print(f"nessun layer offline in {tiles.maps_dir(cfg)} "
                  "(cartelle XYZ o *.mbtiles)")
        for lay in ls:
            print(f"  {lay['name']:<24} {lay['type']:<8} "
                  f"{'OK' if lay.get('available') else 'MANCA'}  {lay.get('path', '')}")
            extra = []
            if lay.get("format"):
                extra.append(f"format={lay['format']}")
            if lay.get("bounds"):
                extra.append(f"bounds={lay['bounds']}")
            print(f"      url: {lay.get('url')}" + ("  " + " ".join(extra) if extra else ""))
        print(f"cartella mappe: {tiles.maps_dir(cfg)}")
        return 0
    if action in ("import", "convert-pbf"):
        src = getattr(args, "path", None)
        if not src:
            print("uso: packetradio map import <file.osm.pbf|file.mbtiles|cartella> [--name N]")
            return 2
        from .core.config import STATE_DIR
        log = STATE_DIR / f"tilemaker-{tiles.default_layer_name(src)}.log"
        pbf = str(src).lower().endswith(".pbf")
        print(("conversione PBF in corso (puo' richiedere minuti)..." if pbf
               else "importazione in corso..."))
        if action == "convert-pbf":
            res = tiles.convert_pbf(cfg, src, name=args.name, bbox=args.bbox,
                                    log_path=log, progress=print)
        else:
            res = tiles.import_map(cfg, src, name=args.name, bbox=args.bbox,
                                   log_path=log, progress=print)
        print(("OK   " if res.get("ok") else "FAIL ") + str(res.get("detail")))
        if res.get("ok"):
            nm = res.get("name") or tiles.default_layer_name(res.get("path", ""))
            print(f"layer '{nm}' pronto (auto-scan di {tiles.maps_dir(cfg)}) — ricarica la mappa")
            print(f"per usarlo come default: packetradio config set map_default_layer {nm}")
        return 0 if res.get("ok") else 1
    if action == "download":
        res = tiles.download(cfg, bbox_text=args.bbox or "", zooms_text=args.zoom or "8-12",
                             source=args.source or "topo", out=args.out,
                             throttle=args.throttle, progress=print,
                             max_tiles=args.max_tiles)
        print(("OK   " if res.get("ok") else "FAIL ") + str(res.get("detail")))
        if res.get("ok"):
            print(f"layer pronto: '{Path(res['dir']).name}' "
                  f"(auto-scan di {tiles.maps_dir(cfg)}) — ricarica la mappa")
        return 0 if res.get("ok") else 1
    port = getattr(args, "port", None) or cfg.get("map_port", 8088)
    srv = mapserver.serve(cfg, port)
    url = f"http://127.0.0.1:{port}/"
    auto_txt = ""
    if not getattr(args, "no_auto", False):
        auto_txt = " · " + aprs_ingest.start_auto(cfg)["detail"]
    off = [l["name"] for l in tiles.layers_info(cfg) if l.get("available")]
    off_txt = (" · offline: " + ", ".join(off)) if off else " · solo online"
    print(f"MAPPA su {url}{auto_txt}{off_txt}  (Ctrl-C per fermare)")
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_sync(args, cfg) -> int:
    res = gen.sync_on_start(cfg)
    if res is None:
        print("profilo non inizializzato (callsign N0CALL): sync saltato")
        return 0
    changed = [p.name for p, st in res if st == "aggiornato"]
    print("sync: " + (", ".join(changed) if changed else "file gia' allineati al profilo"))
    return 0


def cmd_backup(args, cfg) -> int:
    from .core import gen as _gen
    dest = _gen.backup_personal()
    print(f"backup in: {dest}" if dest else "nessun file personale da salvare")
    return 0


def cmd_lang(args, cfg) -> int:
    from . import i18n
    if not args.code:
        i18n.set_lang(cfg.get("ui", {}).get("lang"))
        print(f"lingua: {i18n.current()}  |  disponibili: {', '.join(i18n.LANGUAGES)}")
        return 0
    code = i18n.set_lang(args.code)
    C.set_value(cfg, "ui.lang", code)
    C.save_config(cfg)
    print(f"lingua impostata: {code} ({i18n.LANGUAGES.get(code, code)})")
    return 0


def cmd_ax25(args, cfg) -> int:
    from .core import ax25
    if args.action == "status":
        st = status.ax25_status(cfg)
        print(st["addr"] or "ax0 assente")
        return 0
    res = ax25.up(cfg) if args.action == "up" else ax25.down(cfg)
    print(("OK   " if res["ok"] else "FAIL ") + res["detail"])
    return 0 if res["ok"] else 1


def cmd_ptt_off(args, cfg) -> int:
    res = ptt.release(cfg)
    print(("OK   " if res["ok"] else "FAIL ") + f"[{res['method']}] {res['detail']}")
    return 0 if res["ok"] else 1


def cmd_tone(args, cfg) -> int:
    res = ptt.test_tone(cfg, seconds=args.seconds)
    print(("OK   " if res["ok"] else "FAIL ") + res["detail"])
    return 0 if res["ok"] else 1


def cmd_fldigi(args, cfg) -> int:
    from .core import fldigi
    a = args.action
    if a == "status":
        res = fldigi.status(cfg)
        print(("OK   " if res["ok"] else "FAIL ") + res["detail"])
        return 0 if res["ok"] else 1
    if a == "modes":
        print("modi comuni: " + " ".join(fldigi.COMMON_MODES))
        return 0
    if not args.value:
        print(f"uso: packetradio fldigi {a} <{'MODO' if a == 'mode' else 'FREQ (Hz|kHz|MHz)'}>")
        return 2
    if a == "mode":
        res = fldigi.set_mode(cfg, args.value)
    else:
        hz = fldigi.parse_freq(args.value)
        if not hz:
            print(f"frequenza non valida: {args.value} "
                  "(esempi: 14074000 | 7074k | 7.074 | 14.074 MHz)")
            return 2
        res = fldigi.set_freq(cfg, hz)
    print(("OK   " if res["ok"] else "FAIL ") + res["detail"])
    return 0 if res["ok"] else 1


def cmd_winlink(args, cfg) -> int:
    from .core import winlink
    a = args.action
    if a == "outbox":
        d = winlink.outbox_dir()
        files = sorted(d.glob("*.txt")) if d.is_dir() else []
        if not files:
            print(f"nessun form in {d}")
        for f in files:
            print(f"  {f}")
        return 0
    if a == "rms":
        r = winlink.rms(cfg, mode=args.mode, band=args.band, force=args.force)
        print(r["detail"])
        for ln in r["lines"][:40]:
            print("  " + ln)
        return 0 if r["ok"] else 1
    if a == "connect":
        r = winlink.connect(cfg, gateway=args.gateway, alias=args.alias, url=args.url,
                            timeout=args.timeout)
        print(("OK   " if r["ok"] else "FAIL ") + r["detail"])
        if not r["ok"] and r.get("out"):
            print(r["out"][-800:])
        return 0 if r["ok"] else 1
    # --- ics213 ---
    msg = args.msg
    if args.msg_file:
        try:
            msg = Path(args.msg_file).read_text(encoding="utf-8")
        except OSError as e:
            print(f"impossibile leggere {args.msg_file}: {e}")
            return 2
    if not (args.to and msg):
        print("uso: packetradio winlink ics213 --to <DEST> --subject <OGG> "
              "--msg <TESTO> [--attach] [--send] [--connect-now] [--gateway GW]")
        return 2
    r = winlink.send_ics213(cfg, args.to, subject=args.subject or "ICS-213", message=msg,
                            from_name=args.from_name, attach_form=args.attach,
                            post=args.send, connect_now=args.connect_now,
                            gateway=args.gateway, timeout=args.timeout)
    print(("OK   " if r["ok"] else "FAIL ") + r["detail"])
    if r.get("text") and not args.send:
        print("-" * 62)
        print(r["text"])
    return 0 if r["ok"] else 1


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

    sp = sub.add_parser("gen", help="genera i file personali mancanti (NON sovrascrive gli esistenti)")
    sp.add_argument("--dry-run", action="store_true", help="mostra le differenze senza scrivere")
    sp.add_argument("--overwrite", action="store_true",
                    help="sovrascrive i file esistenti (con backup automatico)")
    sub.add_parser("import", help="importa i valori dai file esistenti nel profilo")
    sub.add_parser("backup", help="salva una copia dei file personali (profilo + config)")
    sub.add_parser("sync", help="allinea i file dei tool al file unico config.json")
    sp = sub.add_parser("logs", help="mostra il log di un tool")
    sp.add_argument("tool", nargs="?", choices=["direwolf", "pat", "rnsd", "yaac"])
    sp.add_argument("--lines", type=int, default=40)
    sp.add_argument("--all", action="store_true", help="unisci tutte le sorgenti con prefisso")
    sp = sub.add_parser("rnode", help="controllo RNode/Heltec tramite rnodeconf")
    sp.add_argument("action", choices=["info", "config", "tnc", "normal", "wifi-on",
                                       "wifi-off", "wifi-scan", "bt-on", "bt-off", "bt-pair",
                                       "eeprom-backup", "update"])
    sp.add_argument("--port")
    sp.add_argument("--ssid")
    sp.add_argument("--psk")
    sp.add_argument("--freq", help="TNC freq (Hz)")
    sp.add_argument("--bw", help="TNC bandwidth (Hz)")
    sp.add_argument("--txp", help="TNC TX power (dBm)")
    sp.add_argument("--sf", help="TNC spreading factor (7-12)")
    sp.add_argument("--cr", help="TNC coding rate (5-8)")
    sub.add_parser("tools", help="elenco tool e stato")
    sp = sub.add_parser("up", help="avvia direwolf (+ profilo o autostart)")
    sp.add_argument("profile", nargs="?", help="nome profilo (vedi config profiles)")
    sub.add_parser("check", help="valida la configurazione prima di avviare")
    sub.add_parser("detect", help="rileva audio/Digirig/udev/hidraw/ADEVICE")
    sub.add_parser("net", help="probe dei dispositivi di rete configurati")
    sp = sub.add_parser("scan", help="scansione LAN per LoRa APRS / ADS-B")
    sp.add_argument("subnet", nargs="?")
    sp = sub.add_parser("adsb-connector",
                        help="collega il readsb locale al feed ADS-B remoto (--net-connector)")
    sp.add_argument("host", nargs="?", help="host del feed (default: adsb.host in config)")
    sp.add_argument("port", nargs="?", type=int, help="porta del feed (default 30005)")
    sp.add_argument("--proto", help="protocollo readsb: beast_in (30005) / sbs_in (30003)")
    sub.add_parser("adsb-loc",
                   help="posiziona readsb/tar1090 sulle coordinate (identity.lat/lon o QRA)")
    sub.add_parser("adsb-perms",
                   help="ripara i permessi del dongle SDR per readsb.service (udev + plugdev)")
    sp = sub.add_parser("device", help="gestione dispositivi di rete (list/add/rm)")
    sp.add_argument("action", choices=["list", "add", "rm"])
    sp.add_argument("name", nargs="?")
    sp.add_argument("dtype", nargs="?",
                    choices=["lora-aprs", "adsb", "rnode-wifi", "reticulum-tcp",
                             "sdr", "spyserver", "agwpe", "kiss-tnc", "direwolf"])
    sp.add_argument("host", nargs="?")
    sp.add_argument("--port", type=int)
    sp.add_argument("--web-port", type=int)
    sp = sub.add_parser("gps", help="GPS u-blox (gpsd + cgps/xgps)")
    sp.add_argument("action", choices=["status", "start", "stop", "restart", "fix", "cgps", "xgps"])
    sp = sub.add_parser("map", help="mappa web (Leaflet) con tile offline + filtri sorgente")
    sp.add_argument("action", nargs="?", choices=["serve", "layers", "download", "import",
                                                  "convert-pbf"],
                    help="serve (default) | layers | download | import | convert-pbf")
    sp.add_argument("path", nargs="?", help="import/convert-pbf: file .osm.pbf, .mbtiles o cartella")
    sp.add_argument("--name", help="import/convert-pbf: nome del layer (default dal file)")
    sp.add_argument("--port", type=int)
    sp.add_argument("--no-auto", action="store_true",
                    help="non avviare l'auto-collect delle stazioni APRS")
    sp.add_argument("--bbox", help="download: 'W,S,E,N' in gradi decimali (es. 11.5,44.5,13.5,46.5)")
    sp.add_argument("--zoom", default="8-12", help="download: zoom (es. 8-12 oppure 10,12)")
    sp.add_argument("--source", choices=["topo", "osm"], default="topo",
                    help="download: sorgente tile (default topo = OpenTopoMap)")
    sp.add_argument("--out", help="download: cartella di uscita (default: maps/<source>)")
    sp.add_argument("--throttle", type=float, default=0.2,
                    help="download: pausa in secondi tra i tile (default 0.2)")
    sp.add_argument("--max-tiles", type=int, default=20000,
                    help="download: limite di sicurezza sul numero di tile")
    sub.add_parser("down", help="ferma tutti i tool")

    for name in ("start", "stop", "open"):
        sp = sub.add_parser(name, help=f"{name} un tool")
        sp.add_argument("tool", choices=process.TOOL_KEYS + (["pat"] if name == "open" else []))
        if name == "start":
            sp.add_argument("--mode", choices=["aprs", "2400"], help="modalità Direwolf (aprs=1200 / 2400)")

    sp = sub.add_parser("peripherals", help="rileva periferiche (audio, CM108, seriali, USB)")
    sp = sub.add_parser("ptt-test", help="test PTT: fa trasmettere la radio")
    sp.add_argument("--seconds", type=float, default=2.0)
    sp = sub.add_parser("tone", help="tono di test sulla scheda audio")
    sp.add_argument("--seconds", type=float, default=1.0)
    sp = sub.add_parser("fldigi", help="fldigi via XML-RPC: status|mode|freq|modes")
    sp.add_argument("action", choices=["status", "mode", "freq", "modes"])
    sp.add_argument("value", nargs="?")
    sp = sub.add_parser("winlink", help="Winlink/Pat: form ICS-213 + connect rapido")
    sp.add_argument("action", choices=["ics213", "connect", "rms", "outbox"])
    sp.add_argument("--to", default="", help="destinatario (RMCALL o CALL@winlink.org)")
    sp.add_argument("--subject", "-s", default="ICS-213")
    sp.add_argument("--msg", default="", help="testo del messaggio")
    sp.add_argument("--msg-file", help="legge il testo del messaggio da file")
    sp.add_argument("--from-name", default="", help="campo 2 FROM del form ICS-213")
    sp.add_argument("--attach", action="store_true", help="allega il file del form ICS-213")
    sp.add_argument("--send", action="store_true", help="posta in outbox Pat (pat compose)")
    sp.add_argument("--connect-now", action="store_true", help="dopo l'invio esegue pat connect")
    sp.add_argument("--gateway", help="nominativo RMS (RMCALL) o URL ax25:///CALL")
    sp.add_argument("--alias", help="alias di connect di Pat (es. telnet)")
    sp.add_argument("--url", help="URL completo per pat connect")
    sp.add_argument("--mode", default="ax25", help="rmslist: modo (default ax25)")
    sp.add_argument("--band", default="2m", help="rmslist: banda (default 2m)")
    sp.add_argument("--force", action="store_true", help="rmslist: riscarica l'elenco")
    sp.add_argument("--timeout", type=int, help="timeout in secondi")
    sub.add_parser("ptt-off", help="forza PTT OFF (sblocca la radio)")
    sp = sub.add_parser("ax25", help="AX.25 / packet IP (ax0): up|down|status")
    sp.add_argument("action", choices=["up", "down", "status"])
    sp = sub.add_parser("lang", help="lingua interfaccia (it|en|ru)")
    sp.add_argument("code", nargs="?", choices=["it", "en", "ru"])
    sp = sub.add_parser("contacts", help="contatti Reticulum (destination hash): list/add/rm")
    sp.add_argument("action", choices=["list", "add", "rm"])
    sp.add_argument("name", nargs="?")
    sp.add_argument("destination", nargs="?")
    sp = sub.add_parser("rnsync", help="aggiorna l'IP RNode nel ~/.reticulum/config")
    sp.add_argument("--dry-run", action="store_true")

    sub.add_parser("tui", help="avvia la TUI (Textual)")
    sub.add_parser("gui", help="avvia la GUI desktop (Tkinter)")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    cfg = C.load_config()
    handlers = {
        "status": cmd_status, "config": cmd_config, "gen": cmd_gen, "import": cmd_import,
        "start": cmd_start, "stop": cmd_stop, "tools": cmd_tools,
        "up": cmd_up, "down": cmd_down, "open": cmd_open,
        "peripherals": cmd_peripherals, "ptt-test": cmd_ptt, "ptt-off": cmd_ptt_off, "tone": cmd_tone,
        "fldigi": cmd_fldigi, "winlink": cmd_winlink,
        "ax25": cmd_ax25, "lang": cmd_lang, "backup": cmd_backup, "sync": cmd_sync,
        "logs": cmd_logs, "rnode": cmd_rnode,
        "check": cmd_check, "detect": cmd_detect, "net": cmd_net, "map": cmd_map, "gps": cmd_gps,
        "scan": cmd_scan, "device": cmd_device, "adsb-connector": cmd_adsb_connector,
        "adsb-perms": cmd_adsb_perms, "adsb-loc": cmd_adsb_loc,
        "contacts": cmd_contacts, "rnsync": cmd_rnsync,
        "tui": cmd_tui, "gui": cmd_gui,
    }
    return handlers[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
