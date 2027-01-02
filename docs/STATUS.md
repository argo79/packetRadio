# STATUS / Handoff — packetRadio Control

Ultimo aggiornamento: vedi `git log -1`. File guida: `docs/CONTROL.md`, `docs/EMERGENCY.md`, `README.md`.

## Stack
- Python: `packetradio/core/*` (core), `cli.py` (CLI), `tui.py` (Textual), `gui.py` (Tkinter), `i18n.py` + `locales/{it,en,ru}.json`.
- Config unico: `~/.config/packetradio/config.json` (0600) + `gen`/`sync` (backup, no overwrite).

## Fatto e testato
- **Disponibilita a 3 livelli** (GUI+TUI): interfacce (audio/rnode/gps/sdr) -> tool -> sotto-tool APRS (igate/beacon_rf/digipeat).
  Stati `absent/ready/active`; pallini `-/o/*` e pulsanti grigio/profilo-verde/verde-pieno. Regole: audio condiviso
  (Direwolf vs fldigi/JS8Call/QSSTV...), SDR esclusivo, RNode; pat/ax25/tncattach richiedono Direwolf; rnsd<-KISS; gpsd<-GPS.
- **Interfacce**: IF AUDIO/RNODE/GPS/SDR con **pallino** (● in uso da un tool · ○ disponibile · – assente) +
  selezione istanza (`iface_sel`) AUDIO/SDR (GUI+TUI); `enumerate_ifaces` (piu audio Digirig/CM108, piu SDR
  USB **o esterni/IP** `sdr|adsb|rtl-tcp|spyserver`, + device di rete: lora-aprs->aprs, adsb, reticulum-tcp,
  rnode-wifi). Niente toggle "permesso": l'interfaccia è usabile se presente.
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
- **UI v0.2.9/v0.2.10 — INTERFACCE = info + stato reale + pulsanti dedicati**:
  ogni interfaccia radio è un **blocco uniforme**: `titolo/info hardware` + **pallino**
  (● **in uso da un tool** · ○ disponibile · – assente, da `iface_devices().running`) + **pulsanti
  dedicati**:
  `AUDIO · Digirig [plughw:1,0]` (+ DIREWOLF) · `RNODE · tty (VID:PID)` + `INFO/TNC/NORMAL/WIFI/BT`
  in **una riga** · `GPS · tty (VID:PID)` + `STATUS/GPSD START/GPSD STOP/CGPS` · `SDR · …`.
  **Niente più toggle "attivazione" né mascheramento `interfaces.*`** (il verde = uso reale:
  audio→Direwolf/modi digitali, rnode→rnsd, gps→gpsd, sdr→app SDR/ADS-B). Selettore istanza
  AUDIO/SDR visibile **solo se >1 device**.
  **RNODE**: modalità **TNC/NORMAL/WIFI/BT** mutuamente esclusive (`rnode.mode`), **BT** =
  `rnodeconf -b/-B/-p` con **PIN 123456** (`rnode.bt_pin`, `rnode.bt_on/off/pair`).
  **SDR robusto**: dongle USB (VID noti `_SDR_VIDS`) **oppure** SDR esterno/IP
  (`sdr|adsb|rtl-tcp|spyserver` in `devices`, `sdr_net_devices()`); es. `SDR · ADSB 192.168.1.23:30005`.
  **ADS-B in TOOLS**: `network.open_device_web(cfg, "adsb")` apre `http://<ip>:<web_port>`.
  **NET**: solo interfacce radio (`scan_host` scarta gli `unknown`, cioè host con solo web 80/8080),
  riga `IP  porta:ruolo …  [tipo]` senza `*` né `ping`.
  **Parametri RNode da `~/.reticulum/config`** (`reticulum.rnode_params()`) in TUI CONFIG e GUI.
  INTERFACCE in **due colonne**: sinistra controlli, destra **MAPPA/IMP MAPPA + log** (`#periphst`).
- **v0.2.32 — percorso "nuovo utente" per la posizione (senza CLI)**:
  - `start_adsb_local(cfg)` (pulsante **ADS-B 1090** in TUI/GUI) ora chiama
    `apply_adsb_location(cfg, restart_if_unchanged=False)`: riapplica `--lat/--lon` a readsb
    dal config se è cambiato (nessun restart inutile) e, se mancano le coordinate, lo dice
    nel messaggio ("posizione: coordinate mancanti…"). Il nuovo `restart_if_unchanged=False`
    di `apply_adsb_location` evita restart quando la config è già a posto.
  - GUI **CONFIGURAZIONE → IDENTITÀ**: aggiunti i campi **`identity.lat`** e **`identity.lon`**
    (+ etichette i18n it/en/ru); la TUI mostra la riga `coordinate`.
  - README (quickstart) e `docs/CONTROL.md` (sezione IDENTITÀ): percorso completo per chi
    scarica il repo → `setup_packet.sh` chiede **QRA + coordinate** e le salva nel config
    eseguendo `adsb-loc`; in alternativa `packetradio config set identity.locator JN65CO`
    (+ `identity.lat`/`identity.lon`) e `packetradio adsb-loc`, oppure il pulsante **ADS-B 1090**.
- **v0.2.31 — posizione del ricevitore: `--lat/--lon` in readsb + QRA/coordinate nel config**:
  tar1090 apriva a New York perché il suo default è `DefaultCenterLat 40.56 / -73.66` e non
  trovava coordinate (readsb senza `--lat/--lon` → `receiver.json` senza `lat/lon`; la web UI di
  tar1090 **non** ha un campo coordinate). Ora: `identity.lat`/`identity.lon` (nuovi campi nel
  config generale, decimali) e `locator.origin()` che preferisce le coordinate esplicite al QRA;
  `sdr.apply_adsb_location(cfg)` scrive `--lat <lat> --lon <lon>` in `RECEIVER_OPTIONS` di
  `/etc/default/readsb` (idempotente, `.bak`, sostituisce vecchie coordinate, conserva le altre
  opzioni) + `systemctl restart readsb` → `receiver.json` ha `lat/lon` → tar1090 centra sulla
  stazione. CLI **`packetradio adsb-loc`**. `setup_packet.sh`: `prompt_identity()` chiede
  **QRA + coordinate** (default: valori attuali, coordinate derivabili dal QRA) e
  `apply_identity_to_config()` li salva con `packetradio config set identity.locator|lat|lon`
  + `packetradio adsb-loc`. Applicato dal vivo: `--lat 45.6042 --lon 12.2083` (JN65CO),
  `receiver.json` → `lat 45.604200, lon 12.208300`.
- **v0.2.30 — causa vera del readsb in auto-restart: `User=readsb` senza accesso al dongle**:
  il servizio (`/usr/lib/systemd/system/readsb.service`) gira come **`User=readsb`** (uid 134,
  gruppo `nogroup`/`dialout`/`plugdev`); il dongle `0bda:2838` è però assegnato da udev al gruppo
  **`kismet`** (`root:kismet 0660` + ACL `gary`) → "Permission denied" → `activating (auto-restart)`:
  **`sudo reboot` non c'entra e non risolve**. Nuovo `sdr.adsb_perms_fix()`: scrive
  `/etc/udev/rules.d/rtl-sdr.rules` (0bda:283x → `GROUP="plugdev"`, `MODE="0660"`),
  `usermod -aG plugdev readsb`, `udevadm control --reload-rules` + `udevadm trigger
  --action=change --subsystem-match=usb`, `systemctl restart readsb` — un solo `sudo`.
  CLI: **`packetradio adsb-perms`** (sudo interattivo). `setup_packet.sh` aggiunge anche
  `usermod -aG plugdev <User= del unit>` e il messaggio di errore rimanda a `packetradio adsb-perms`.
- **v0.2.29 — CLI `adsb-connector` (sudo interattivo) + doc ADS-B**:
  nuovo sottocomando `packetradio adsb-connector [host] [porta] [--proto beast_in|sbs_in]`:
  `sdr.apply_adsb_connector(..., interactive=True)` usa `sudo` **normale** (chiede la password
  nel terminale) invece di `sudo -n` → così il connector si può applicare anche quando sudo
  non è passwordless (TUI/GUI restano su `sudo -n` e mostrano il comando da copiare).
  Rimane in docs/CONTROL.md lo schema ADS-B (readsb locale → `/run/readsb/aircraft.json` →
  tar1090 locale + nostra mappa). Rimossa la directory residua `/tmp/readsb-remote`.
- **v0.2.28 — tar1090 LOCALE collegato al feed remoto 30003/30005**:
  `sdr.apply_adsb_connector()` aggiunge `--net-connector host,port,proto` a `/etc/default/readsb`
  (`NET_OPTIONS`, con `.bak`, idempotente) e fa `systemctl restart readsb`: il **tar1090 locale**
  mostra così anche gli aerei del feed remoto (insieme al dongle locale).
  **TOOLS `ADS-B`** (online) applica il connector e apre il **tar1090 locale**; rimosso il
  collettore net-only separato (`/tmp/readsb-remote`). La nostra mappa legge `/run/readsb/aircraft.json`
  (sorgente unica `ADS-B`). **Flicker APRS**: cache 20s dell'ultimo `positions.snapshot()` non vuoto.
- **v0.2.27 — viewer online = tar1090 del device + lettura stabile**:
  **TOOLS `ADS-B`** (feed online) ora apre il **tar1090 del device remoto** (`http://<host>/tar1090/`,
  `sdr.adsb_remote_viewer_url`) — non più la nostra mappa; `ADS-B 1090` resta il tar1090 locale.
  La **nostra mappa** resta l'aggregata (APRS + ADS-B locale/online con spunte).
  `mapserver._load_aircraft_json()` legge `aircraft.json` con retry + ultimo valore valido (niente
  flicker degli aerei su errori transitori di lettura).
- **fix v0.2.26 — protocolli `--net-connector` invertiti**:
  in readsb `_in` = **ricevi** dal feed, `_out` = invii → usavo `beast_out`/`sbs_out` (riceveva 0
  messaggi). Ora `30005 → beast_in`, `30003 → sbs_in` (verificato: `beast_in` 91 msg, `sbs_in`
  40 msg, 1 aereo). Un collettore remoto stantio con protocollo sbagliato viene fermato e
  riavviato (`_remote_matches`). Messaggio locale: se `readsb.service` fallisce per permessi →
  `sudo reboot`.
- **v0.2.25 — viewer ADS-B online + mappa aggregata (APRS + ADS-B)**:
  `mapserver._adsb_positions()` legge gli `aircraft.json` di readsb **locale** (`/run/readsb`) e
  **online** (`/tmp/readsb-remote`) → gli aerei compaiono sulla **mappa nostra** come sorgenti
  `ADS-B locale` / `ADS-B online` con distanza/azimut e **filtro a spunta** automatico;
  `open_map(..., only="ADS-B online")` apre la mappa già filtrata (`?only=`).
  **TOOLS `ADS-B`** (feed online) = avvia il collettore net-only e apre la **mappa nostra filtrata**
  sul feed online; **`ADS-B 1090`** apre il viewer **tar1090** locale.
- **fix v0.2.24 — flag readsb + viewer tar1090**:
  `--net-connector` protocollo corretto (**`beast_out`** per 30005, **`sbs_out`** per 30003) e
  **rimosso `--net-web-port`** (non esiste in readsb → causava "readsb --usage … valid parameters").
  **ADS-B 1090 (locale)**: readsb è un servizio (`readsb.service`, dongle 1090) → apre il viewer
  **tar1090** (`http://localhost/tar1090`), non avvia un secondo readsb.
  **ADS-B online**: readsb **net-only** sul feed remoto (`--write-json /tmp/readsb-remote`,
  API 30106, nessun conflitto col servizio locale); rilevato via `pgrep -f readsb-remote`.
- **fix v0.2.23 — permessi SDR (readsb)**:
  `setup_packet.sh` aggiunge l'utente al gruppo **`plugdev`** (`usermod -aG dialout,audio,plugdev`),
  installa la **regola udev RTL-SDR** (`/etc/udev/rules.d/rtl-sdr.rules`, VID `0bda:283x`,
  `GROUP="plugdev"`) + `udevadm reload/trigger`, e se `readsb.service` fallisce con
  "Permission denied" avvisa di **riavviare** (`sudo reboot`).
- **fix v0.2.22 — installazione readsb**:
  `readsb` **non è nei repo apt** (c'è `dump1090-mutability`). `install_adsb()` ora usa lo script
  ufficiale **wiedehopf `readsb-install.sh`** (compila readsb + crea/abilita `readsb.service`),
  fallback apt `dump1090-fa`; tolto `readsb` da `SDR_PKGS` (non faceva fallire più l'install SDR).
  Il codice accetta `readsb` **o** `dump1090-fa` (`sdr._adsb_exe()`); messaggio guida aggiornato.
- **UI v0.2.20 — GPSD toggle, strip con online, ADS-B locale 1090**:
  **GPSD** = un solo pulsante toggle (verde se attivo; click avvia/ferma) — TUI e GUI.
  **strip IFACE**: aggiunge le interfacce **online** con nome breve e pallino
  (`· ADSB ○ LORA ○ RNS ○ …`, ● = attiva in `net_active`); SCAN RETE automatico all'avvio.
  **ADS-B gating**: tool ADS-B disponibile se **feed online registrato** (`adsb.host`) **oppure**
  **SDR locale attiva** (rimosso da dipendenze sdr). Nuovo **`adsb_local`** (SDR attiva + dongle):
  **`sdr.start_adsb_local()`** = `readsb --device 0 --net --net-web-port 8083` (1090 MHz, dongle
  locale) + viewer. In TOOLS nuovo pulsante **`ADS-B 1090`**; `ADS-B` resta per il feed online.
- **UI v0.2.19 — ADS-B gating + setup**:
  tool **ADS-B** disponibile **solo** se: interfaccia **SDR attivata** (`interfaces.sdr`) **e** feed
  registrato (`adsb.host`, da `USO FEED`) — non più per il solo device configurato.
  **`setup_packet.sh`**: opzione **`--upgrade`** (apt-get update + upgrade del sistema);
  `install_adsb()` è **idempotente** e installa **readsb** (fallback dump1090-fa) come
  **servizio systemd** (`readsb.service`, 1090 MHz, viewer :8082) + **tar1090** (script wiedehopf).
  Ogni rilancio verifica cosa manca e ripara, senza toccare i config.
- **UI v0.2.18 — ADS-B con scelta porta, collettore+viewer, focus fix**:
  **focus**: i pulsanti non cambiano aspetto su `:focus` (niente più "selezione" che
  evidenziava entrambe le colonne). **Titoli di sezione** con classe `.sect` (colore azzurro
  diverso dalle intestazioni verdi + `margin-top`).
  **ADS-B**: `service_label` mostra **tutte le porte** (`ADSB host (30003 SBS · 30005 Beast)`);
  dopo ATTIVA l'utente **sceglie** `[30003 SBS]` o `[30005 Beast]` (quello scelto è b-on e salva
  `adsb.host/port/protocol`; click = toggle).
  **Tool ADS-B**: `sdr.start_adsb_client(cfg)` avvia **readsb** locale
  (`readsb --net-only --net-connector host,porta,protocollo --net-web-port 8082`) che legge il
  feed remoto e serve il **visualizzatore aerei** su `http://localhost:8082`. `setup_packet.sh`
  installa `readsb` (+ nota tar1090).
- **UI v0.2.17 — pallino = attivazione, tool nascosti se spenta**:
  il **pallino** delle interfacce (header + strip `IFACE`) riflette l'**attivazione nell'app**
  (`interfaces.*`): ● attiva · ○ disponibile · – assente (non più i processi di sistema: un `gpsd`
  o `rnsd` esterno NON colora più verde GPS/RNODE). I **pulsanti dei tool** dei blocchi locali
  sono in contenitori (`#audbox`, `#rnodebox`, `#gpsbox`, `#sdrsel`) e sono **assenti** finché
  l'interfaccia non è attivata (ATTIVA), come i dispositivi online (uniforme). I pulsanti dei tool
  restano verdi quando il processo è in esecuzione (`pgrep`).
- **UI v0.2.16 — attivazione interfacce, colori invertiti**:
  **demoni di nuovo via `pgrep`** (processi esistenti, anche avviati da altri): se una sessione
  `rnsd` esiste → RNSD/RNode verdi. **RNODE**: ○ se rilevato (seriale/WiFi), ● se **connesso/attivo**
  (`rnsd` attivo oppure `rnode.mode` TNC/NORMAL/WIFI/BT).
  **Gating di attivazione** ripristinato (`interfaces.*`): interfaccia spenta → tool dipendenti
  grigi (`fldigi` richiede audio, `gqrx/rtl433/dump1090` richiedono SDR…). Ogni blocco locale ha il
  pulsante **ATTIVA/SPEGNI** inline nel titolo (classi `.act`/`.act-on`); i **dispositivi di rete**
  hanno **ATTIVA/SPEGNI** che sblocca i loro tool (stato in `net_active`), impaginati come i locali.
  **Spaziatura** maggiore tra le sezioni (`.hdrrow`/`.netrow` margin). **Colori invertiti**:
  attivo = **arancio pieno** (`b-on`), intestazioni = **verde** (esperimento leggibilità).
- **UI v0.2.15 — verde solo per le NOSTRE istanze**:
  `process.track(tool,pid)` / `our_running(tool)` con PID file in `STATE_DIR/pids/<tool>.pid`
  (registrati in `_spawn` di direwolf/pat/rnsd/yaac/socat, `apps.launch`, `sdr.start_rtl433/
  start_dump1090`, `gps.start`). `status.collect`, `_running_x` e `iface_devices()` usano le
  **nostre** istanze: un `rnsd`/`gpsd`/`fldigi` avviato da altri programmi NON colora più verde
  (pallino ○, pulsante neutro). `b-ready` ora ha **bordo neutro** (non verde): "disponibile" non
  sembra più "attivo"; solo `b-on` (verde pieno) = in esecuzione.
- **UI v0.2.14 — azioni di rete per tipo**:
  `adsb` → **`USO FEED`** (registra `adsb.host/port` = porta **dati** trovata 30003/30005;
  `network.register_adsb_feed`) e il tool **ADS-B** in TOOLS usa il feed (`network.adsb_monitor_url`).
  `reticulum-tcp (4242)` → **`AGGIUNGI RNS`** (`reticulum.add_tcp_interface` → `TCPClientInterface`
  in `~/.reticulum/config`). `rnode-wifi (7633)` → **`AGGIUNGI RNODE`**
  (`reticulum.set_rnode_tcp` → `RNodeInterface port=tcp://host`). `lora-aprs` → **`APRI WEB`** +
  **`KISS APRS`** (`network.register_lora_kiss` → device `lora-aprs` per `aprs_ingest`).
  `direwolf/kiss-tnc/agwpe` → **`PACKET`**. `rtl-tcp/spyserver` → **`ATTIVA SDR IP`**.
  Niente più "APRI WEB" a caso sulle porte dedicate.
  **Audio**: `hw()["audio"]` = **Digirig/CM108 presente** (`hardware.cm108_devices()`, non una
  scheda audio qualunque): senza Digirig i modi digitali/Direwolf/PTT-TONE sono grigi.
- **UI v0.2.13 — niente gating, layout compatto**:
  **rimosso del tutto `interfaces.*`** (nessun mascheramento): **rilevato = utilizzabile**, i
  pulsanti delle periferiche locali (DIREWOLF/RNODE/GPS/SDR) e i device online sono attivi appena
  rilevati; tolta la scritta `· OFF (CONFIG)` e le caselle INTERFACCE in GUI CONFIG.
  **Dispositivi in rete su una riga** (etichetta + pulsanti inline, `.netrow`), meno spazio verticale;
  **ADS-B → pulsante `MAPPA`** (apre la web UI del device, es. tar1090); gli altri `APRI WEB`.
  **Focus**: il log della colonna destra è in `#periphlog` scrollabile/focusabile (↑/↓ scorrono il
  log, non i pulsanti a sinistra) e il focus dei pulsanti non usa più `border: double` (niente
  evidenziazione incrociata tra le colonne). RNODE header su una riga (PIN 123456).
- **UI v0.2.12 — fix mirati**:
  **nomi device**: `hardware.usb_device_name()` → `RNODE · /dev/ttyACM0 (303a:1001 · Heltec)`,
  `GPS · /dev/ttyACM1 (1546:01a7 · u-blox 7)`.
  **SDR scorporate**: interfaccia SDR = **solo dongle USB** (rimosso il merge dei device di rete
  e il selettore "SDR 1/2"); i SDR di rete (adsb/rtl-tcp/spyserver) restano righe separate in
  DISPOSITIVI IN RETE; i tool SDR scelgono (USB default / `sdr.tcp_host` via `ATTIVA SDR IP`).
  **GPS**: `GPS STATUS`/`CGPS` = controlli neutri (mai verdi); solo `GPSD START` verde se attivo
  (`gps_status`/`gps_cgps` chiavi separate da `gpsd`).
  **gating `interfaces.*` ripristinato** (senza toggle verde): `interfaces.audio|rnode|gps|sdr=false`
  → tool dipendenti grigi; il titolo mostra `· OFF (CONFIG)`; abilitazione da GUI CONFIGURAZIONE
  (booleani `interfaces.*`) o `packetradio config set interfaces.audio true`.
  **PAT**: pulsante `APRI WEB` (http://127.0.0.1:8080) al posto di `PAT CONNECT`.
- **UI v0.2.11 — dispositivi di rete come interfacce**:
  due pulsanti separati **RILEVA** (hardware locale) e **SCAN RETE** (rete); rimosso **NET**.
  `SCAN RETE` chiama `network.services(cfg)`: **un servizio = una riga** (host con più servizi →
  più righe), con info + **pulsanti di gestione** per tipo: `APRI WEB` (web_port), `ATTIVA SDR IP`
  (rtl-tcp/spyserver → `sdr.tcp_host/port`; poi GQRX/RTL433 usano l'host remoto, rtl_433 con
  `-d rtl_tcp:host:port`), `RNS` (rnode-wifi/reticulum-tcp → rnsd), `PACKET` (direwolf/kiss-tnc/
  agwpe/lora-aprs → `packet_ip.kiss_host/port`). Righe dinamiche in TUI (`#netlist`) e GUI.
  Pulsanti allineati (RNODE su due righe `INFO·TNC·NORMAL` / `WIFI·BT`).
- **RETE / NET unificato (v0.2.5)**: `network.scan()` cerca anche **SDR in ascolto** (rtl_tcp :1234,
  spyserver :5555) e radio su **KISS :8001 / AGWPE :8000** (identify: direwolf 8000+8001, kiss-tnc,
  agwpe, lora-aprs, rtl-tcp, spyserver, adsb, rnode-wifi, reticulum-tcp) con cache 15s;
  `network.net_all(cfg)` fonde **configurati + rilevati** (dedup per host; gli host con solo web
  80/8080 = `unknown` vengono scartati: in NET solo interfacce radio, senza `*`);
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
