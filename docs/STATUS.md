# STATUS / Handoff — packetRadio Control

Ultimo aggiornamento: vedi `git log -1`. File guida: `docs/CONTROL.md`, `docs/EMERGENCY.md`, `README.md`.

## Stack
- Python: `packetradio/core/*` (core), `cli.py` (CLI), `tui.py` (Textual), `gui.py` (Tkinter), `i18n.py` + `locales/{it,en,ru}.json`.
- Config unico: `~/.config/packetradio/config.json` (0600) + `gen`/`sync` (backup, no overwrite).

## Fatto e testato
- **Disponibilita a 3 livelli** (GUI+TUI): interfacce (audio/rnode/gps/sdr) -> tool -> sotto-tool APRS (igate/beacon_rf/digipeat).
  Stati `absent/ready/active`; pallini `-/o/*` e pulsanti grigio/profilo-verde/verde-pieno. Regole: audio condiviso
  (Direwolf vs fldigi/JS8Call/QSSTV...), SDR esclusivo, RNode; pat/ax25/tncattach richiedono Direwolf; rnsd<-KISS; gpsd<-GPS.
- **Interfacce**: IF AUDIO/RNODE/GPS/SDR (toggle `interfaces.*`) + selezione istanza (`iface_sel`) AUDIO>/SDR> (GUI+TUI);
  `enumerate_ifaces` (piu audio Digirig/CM108, piu SDR, + device di rete: lora-aprs->aprs, adsb, reticulum-tcp, rnode-wifi).
- **Multi-Direwolf**: `start_direwolf(mode, instance, audio)` + `_instance_conf` (porte offset 8001+2N / 8000+2N, ADEVICE scelto).
- **Direwolf modi**: TNC 1200 puro / APRS / 2400; toggle `aprs.digipeat`.
- **RNode**: info/config/TNC (default 869.525/250/SF9/CR5 + modal)/normal/WiFi (scan+PSK cifrata)/leave/porta dinamica/controllo banda.
- **GPS** (gpsd/cgps/xgps), **RETE** (scan/net/device/web; 7633 rnode-wifi, 4242 reticulum-tcp),
  **Reticulum** (rnsd, rnstatus, contatti, NomadNet/rnx/rnsh/rncp), **modi digitali+SDR**
  (fldigi/flmsg/js8call/wsjtx/freedv/qsstv/gqrx/rtl433/dump1090) con conflitto audio,
  **emergenza APRS POS/SOS** (`core/aprs_tx.py`).
- **Mappa**: `core/aprs_ingest.py` (store STATIONS, KISS+log Direwolf), `mapserver` `/positions.json` con marker
  colorati per sorgente (RF/LoRa/iGate), pulsante **MAPPA** (GUI/TUI) via `mapserver.open_map()`.
- **Punto 1 — locator/distanza**: `core/locator.py` (Maidenhead<->latlon, haversine, bearing, rosa dei venti).
  Lista stazioni TUI/GUI con **distanza + azimut** dal locator `identity.locator`, ordinata per distanza.
- **Punto 2 — fldigi XML-RPC**: `core/fldigi.py` (`status`, `set_mode`, `set_freq`, `parse_freq`) + CLI
  `packetradio fldigi status|mode|freq|modes` + pulsanti **FLDIGI MODO/FREQ/STATO** (GUI+TUI) + sezione config `fldigi.*`.
- **Punto 3 — Winlink**: `core/winlink.py` (form **ICS-213**, `pat compose` da stdin, `pat connect` rapido, `rmslist`)
  + CLI `packetradio winlink ics213|connect|rms|outbox` + **ICS-213 / PAT CONNECT** in GUI (form Toplevel) e TUI.
- **Punto 4 — mappa**: pannello con filtri persistenti + lista stazioni (km/azimut/eta), marker casa dal locator,
  fit-bounds (niente piu salti di vista), `/meta.json`; **auto-collect** stazioni (`aprs_ingest.start_auto/stop_auto`,
  `map_auto_seconds`, pulsanti **AUTO STAZ** GUI/TUI, avviato da `packetradio map` / `open_map`).
- **Punto 5 — istanza -> KISS**: `process.dw_instance/dw_ports/kiss_port`; Direwolf, `packetnet.conf` (`KISS_PORT`),
  `tncattach`, `ax25_up` e `status` usano la **porta KISS dell'istanza selezionata** (8001+2N); ax25 fa `sync` prima di up/down.
- **Mappa offline**: `core/tiles.py` (cartelle XYZ con **zero-padding** + `*.mbtiles` con **flip Y** TMS->XYZ),
  **Leaflet locale** (`packetradio/static`, niente CDN), endpoint `/tiles/<layer>/<z>/<x>/<y>.png` +
  selettore strati (offline / OSM online / **OpenTopoMap**), `map layers` e `map download`
  (`--bbox --zoom --source topo|osm`), auto-scan di `maps/` (gitignored: mappe utente copiate li').
- **UI riordinata (v0.2.4)**: TUI INTERFACCE in ordine logico (RILEVA in alto -> IF -> RNode/WiFi
  con **WF SCAN** -> TEST -> GPS -> RETE); TOOLS in **2 colonne scrollabili**; GUI TOOLS in 2 colonne
  (etichetta sopra, pulsanti sotto). **Gating unico** (`availability.BUTTON_ACTIONS`): STOP/DOWN
  cliccabili solo se il servizio e' attivo, controlli (fldigi_ctl, rnsd_apps, ptt_test/tone_test,
  rnode_*) solo con il tool/hardware pronto.
  **3 stati visivi** in TUI: verde pieno (`b-on`) = attivo, neutro = disponibile, grigio = assente;
  il focus NON cambia colore (Textual usava `text-style: reverse` sul focus -> ora `bold` + tint
  transparent). PTT TEST resta cliccabile anche con Direwolf attivo (usa il PTT, non la scheda);
  TONE resta bloccato se Direwolf occupa la scheda audio.
- **UI v0.2.8**: niente piu' toggle "IF/permesso" (l'hardware presente e' usabile); `iface_devices()`
  elenca le **istanze con hardware esatto** (AUDIO n: `Digirig [plughw:1,0]`; SDR n: `0bda:2838 Realtek…`;
  RNODE `tty (VID:PID)`; GPS `tty (VID:PID)`), click = seleziona (`iface_sel`). Riga unica DIREWOLF:
  DW 1200 / 2400 / **TNC 1200** / **TNC 2400** (+ STOP; `tnc2400` = packet2400 puro KISS per tncattach).
  Prima riga INTERFACCE = RILEVA + SCAN RETE. Strip: `IFACE` (● in uso/○ presente/– assente) e
  `SERV` (● gira). Segnalazione `AUDIO · assente` / `SDR · assente` se nessun device.
- **UI v0.2.9 — INTERFACCE = attivazione + info, tool in TOOLS**:
  un **toggle per interfaccia** (`AUDIO/RNODE/GPS/SDR` ON/OFF, 3 stati: verde=attivata,
  neutro=esclusa, grigio=assente) con `availability.iface_on/set_iface` + **mascheramento**
  (`interfaces.*=false` → tool dipendenti `absent`: audio→Direwolf/modi digitali/PTT-TONE,
  sdr→rtl433/dump1090/gqrx, rnode→modalità/info, gps→gpsd); `iface_devices()` espone `on`.
  **RNODE**: modalità **TNC/NORMAL/WIFI/BT** a **ON/OFF e mutuamente esclusive**
  (`rnode.mode` in config; con una attiva le altre sono disabilitate, resta **RNS STATUS**);
  **BT** = `rnodeconf -b/-B/-p` con **PIN 123456** (`rnode.bt_pin`, nuovi `rnode.bt_on/off/pair`).
  **SDR = solo info** (GQRX/RTL433/DUMP1090 e i tool GPS stanno in TOOLS).
  INTERFACCE in **due colonne**: sinistra controlli, destra **MAPPA/IMP MAPPA + log** (`#periphst`).
  **Parametri RNode letti da `~/.reticulum/config`** (`reticulum.rnode_params()`:
  frequency/bandwidth/txpower/spreadingfactor/codingrate/port/enabled) mostrati in TUI CONFIG e
  GUI CONFIGURAZIONE (con `interfaces.*` e `rnode.bt_pin` modificabili in GUI).
- **RETE / NET unificato (v0.2.5)**: `network.scan()` cerca anche **SDR in ascolto** (rtl_tcp :1234,
  spyserver :5555) e radio su **KISS :8001 / AGWPE :8000** (identify: direwolf 8000+8001, kiss-tnc,
  agwpe, lora-aprs, rtl-tcp, spyserver, adsb, rnode-wifi, reticulum-tcp) con cache 15s;
  `network.net_all(cfg)` fonde **configurati + rilevati** (dedup per host, `*` = configurato);
  NET in TUI/GUI/CLI usa `net_all` (prima mostrava solo i configurati). `device add` accetta
  anche `sdr|spyserver|agwpe|kiss-tnc|direwolf`.
- **Mappe PBF (OpenStreetMap)**: `tilemaker` -> MBTiles **vettoriale** (`maps/<nome>.mbtiles`, `format=pbf`);
  `tiles.import_map()` riconosce `.osm.pbf` (converte), `.mbtiles` e cartelle XYZ (copia);
  CLI `map import|convert-pbf` + pulsanti **IMPORTA MAPPA / IMP. CARTELLA** (GUI) e **IMP MAPPA** (TUI);
  `Leaflet.VectorGrid` vendored per i layer vettoriali (stile di default) + auto-rilevamento `y_scheme` tms/xyz.

## Da fare (prossimo)
1. Wizard guidato primo avvio (dati + scelta periferica).
2. Pulsanti AX.25/IP tramite runner privilegiato dedicato (sudoers puntuale).
3. Log viewer avanzato + config Reticulum completa (interfacce RNode WiFi/seriale).
4. Mappa: upload/download tracce, messaggi APRS dalla mappa; packet/termux packaging TUI Android.
5. ICS-213: campi estesi + firma, template Pat (`--template`).

## Test / smoke
```
python3 -m compileall -q packetradio
python3 -m unittest discover -s tests          # 104 test
 timeout 6 python3 -m packetradio gui           # rc 124 = ok
timeout 8 script -qc 'packetradio-tui' /dev/null  # nessun Traceback
```
Regole: non fare overwrite dei config personali; sempre **commit + push** dopo i test.
