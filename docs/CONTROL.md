# packetRadio Control — dashboard per gestire tutto

App di controllo unica per il toolkit packet radio: un **core** Python condiviso +
**CLI**, **TUI** (terminale, anche Termux/Android) e **GUI desktop** nativa (Tkinter,
tema cyber scuro verde/arancio neon).

## Architettura

```
GUI desktop (Tkinter)  ─┐
TUI terminale (Textual) ─┼─ Core Python (packetradio.core)
CLI `packetradio`       ─┘     ├─ config.py  profilo unico ~/.config/packetradio/config.json
                               ├─ gen.py     rigenera direwolf.conf / packetnet.conf / pat / reticulum
                               ├─ process.py start/stop dei tool (direwolf, pat, rnsd, yaac)
                               └─ status.py  stato live (porte, ax0, log, listener)
                               ↓
                    Script esistenti (invariati): start_packet, ax25_up, pat-setup…
```

## Installazione / avvio

From the repo root, senza installare nulla:
```bash
python3 -m packetradio --help
python3 -m packetradio gui        # GUI desktop (serve python3-tk / display)
python3 -m packetradio status     # stato di tutti i componenti
```

Oppure installa i comandi (`packetradio`, `packetradio-tui`, `packetradio-gui`):
```bash
bash setup_packet.sh         # installa anche l'app: comandi + icona desktop GUI
# in alternativa a mano:  pipx install -e .  &&  pipx inject packetradio-control textual
```
Dopo l'installazione i comandi sono su PATH (nessun `python3 -m`):
```bash
packetradio status
packetradio-gui      # GUI (anche doppio clic su "packetRadio Control")
packetradio-tui      # TUI
```
Dipendenze:
- **GUI**: Tkinter (`sudo apt install python3-tk`) — nessun'altra dipendenza.
- **TUI**: `pipx inject packetradio-control textual` (lo fa già `setup_packet.sh`).

## File unico: dove si modifica tutto

Si modifica **un solo file di testo**:
```
~/.config/packetradio/config.json
```
Poi si avvia l'app: `packetradio-tui` / `packetradio-gui`. **All'avvio** i file dei tool
(`~/direwolf.conf`, `~/.config/packetradio/packetnet.conf`,
`~/.config/packetradio/direwolf-packet-2400.conf`, `~/.config/pat/config.json`,
snippet Reticulum) vengono **riallineati automaticamente** al file unico (con backup).
Anche `start_packet` e `configs/ax25_up.sh` fanno `sync` all'avvio.
Comando manuale: `packetradio sync`.

Flusso: **modifichi `config.json` → avvii `packetradio-tui`/`-gui` (o `start_packet` /
`ax25 up`) → tutto usa i nuovi valori.**

## Profilo unico (`~/.config/packetradio/config.json`, permessi 0600)

Sezioni: `identity` (callsign, ssid, locator, aprs_passcode), `audio` (device,
modem, ptt, ptt_hid), `transport` (mode=direwolf|serial-tnc|rnode|heltec,
serial_port, rnode_host...), `aprs` (igserver, lat/lon, beacon), `packet_ip`
(ip, subnet, ssid, baud, peer, kiss_mode...), `winlink` (engine, agwpe_addr,
password, listen_ax25), `reticulum` (enabled), `tools.autostart`.

```bash
python3 -m packetradio config init
python3 -m packetradio config set identity.callsign IU3IOK
python3 -m packetradio config set identity.locator JN65CO
python3 -m packetradio config set packet_ip.ip 44.61.16.2
python3 -m packetradio config show
```

## Generare i file personali

`gen` scrive (compatibili con gli script esistenti) — **tutti fuori dal repo**, in home:
`~/direwolf.conf`, `~/.config/packetradio/direwolf-packet-2400.conf`,
`~/.config/packetradio/packetnet.conf`, `~/.config/pat/config.json`,
`~/.config/packetradio/reticulum-kiss-interface.txt` (interfacce Reticulum generate:
Direwolf/Digirig KISS via `TCPClientInterface kiss_framing=yes` su 127.0.0.1:8001,
alternativa `AX25KISSInterface` su PTY; RNode TNC seriale `KISSInterface`;
per ogni device: `lora-aprs`→8001, `rnode-wifi`→7633, `reticulum-tcp`→4242).
(Così `git pull` non può MAI cancellarli.)
```bash
python3 -m packetradio gen
```
(override del repo per test: `PACKETRADIO_ROOT=/tmp/x`).

> **Regola**: il profilo è la sorgente; questi file sono **generati**.
> `packetradio gen` **non sovrascrive mai un file esistente**: se `~/direwolf.conf`
> (o gli altri) esiste già, lo lascia intatto e **importa** i suoi valori nel profilo.
> Crea solo i file mancanti. Per riscrivere davvero usa `packetradio gen --overwrite`
> (con **backup** automatico in `~/.local/state/packetradio/backup/`).
> `--dry-run` mostra il diff; senza passcode non scrive `IGLOGIN`.

## Comandi CLI principali

| Comando | Cosa fa |
|---|---|
| `packetradio status [--json]` | stato: direwolf (AGWPE/KISS), pat (http, listener), ax0, rnsd, yaac |
| `packetradio tools` | elenco tool e se sono attivi |
| `packetradio up` / `down` | avvia direwolf (+ autostart) / ferma tutto |
| `packetradio start <tool>` / `stop <tool>` | direwolf, pat, rnsd, yaac |
| `packetradio start direwolf --mode aprs` / `--mode 2400` | Direwolf **APRS 1200** oppure **packet 2400** (scelta esplicita) |
| `packetradio peripherals` | rileva periferiche: audio, CM108 (GPIO PTT), seriali, USB, strumenti |
| `packetradio ptt-test [--seconds N]` | test PTT (HID diretto CM108 o `rigctl`); **rilascia sempre** il PTT a fine test |
| `packetradio ptt-off` | forza PTT OFF (GPIO basso) — sblocca la radio se il PTT resta chiuso |
| `packetradio tone [--seconds N]` | tono di test (1 kHz) sulla scheda audio configurata |
| `packetradio fldigi status\|mode <MODO>\|freq <FREQ>\|modes` | **fldigi via XML-RPC** (default `127.0.0.1:7362`): legge/imposta **modo** e **frequenza** (Hz, `7074k`, `7.074`, `14.074 MHz`) |
| `packetradio winlink ics213 --to <DEST> [-s <OGG>] --msg <TESTO> [--attach] [--send] [--connect-now]` | crea il form **ICS-213**, lo posta in outbox (`pat compose`) e opzionalmente connette |
| `packetradio winlink connect [--gateway RMCALL\|--alias telnet\|--url ax25:///CALL]` | `pat connect` rapido (trasmette l'outbox e scarica la posta) |
| `packetradio winlink rms [--band 2m] [--force]` / `packetradio winlink outbox` | elenco RMS (`pat rmslist`) / form ICS-213 generati |
| `packetradio ax25 up\|down\|status` | AX.25 / packet IP (`ax0`): attiva / disattiva via `configs/ax25_up.sh` (sudo) |
| `packetradio lang [it\|en\|ru]` | mostra/imposta la lingua dell'interfaccia (`ui.lang`) |
| `packetradio import` | importa i valori dai file esistenti (direwolf/packetnet/pat/reticulum) nel profilo |
| `packetradio backup` | copia tutti i file personali in `~/.local/state/packetradio/backup/<data>/` |
| `packetradio sync` | riallinea i file dei tool al file unico `config.json` (lo fanno già all'avvio app/script) |
| `packetradio logs <direwolf\|pat\|rnsd\|yaac>` | mostra le ultime righe del log del tool |
| `packetradio rnode info\|config\|tnc\|normal\|wifi-on\|wifi-off\|bt-on\|bt-off\|bt-pair` | controllo RNode/Heltec via `rnodeconf` (porta: `--port` o `transport.serial_port`); BT PIN 123456 |
| `packetradio check` | valida la configurazione prima di avviare |
| `packetradio detect` | rileva audio, Digirig (0d8c), **RNode** (Espressif/FTDI/CP210x), **GPS u-blox (1546)**, tty→VID:PID, udev, hidraw, ADEVICE suggerito |
| `packetradio gps status\|start\|stop\|restart\|fix\|cgps\|xgps` | GPS u-blox: gpsd + client **cgps** (terminale, ok via SSH) / **xgps** (GUI locale); `fix` sistema `/etc/default/gpsd` (DEVICES="" + USBAUTO) |
| `packetradio net` | **NET**: solo interfacce radio (**configurati + rilevati** sulla LAN), riga `IP porta:ruolo … [tipo]` (host con solo web 80/8080 scartati) |
| `packetradio scan [subnet]` | **scansione LAN**: KISS :8001, AGWPE :8000, SDR rtl_tcp :1234 / spyserver :5555, ADS-B :30003/:30005, RNode :7633, Reticulum :4242, web :80/:8080 |
| `packetradio device list\|add\|rm` | gestione dispositivi di rete (`add <nome> <lora-aprs\|adsb\|rnode-wifi\|reticulum-tcp\|sdr\|spyserver\|agwpe\|kiss-tnc\|direwolf> <ip> [--port] [--web-port]`) |
| `packetradio adsb-loc` | **posiziona readsb/tar1090**: scrive `--lat/--lon` in `RECEIVER_OPTIONS` di `/etc/default/readsb` da `identity.lat/lon` o dal QRA `identity.locator` (sudo interattivo) → `receiver.json` con `lat/lon`, tar1090 centra sulla stazione |
| `packetradio adsb-perms` | ripara i **permessi del dongle SDR** per `readsb.service`: regola udev 0bda:283x → gruppo `plugdev`, utente del servizio (`User=readsb`) in `plugdev`, reload+trigger udev, restart readsb (sudo interattivo) |
| `packetradio adsb-connector [host] [porta] [--proto beast_in\|sbs_in]` | collega il **readsb locale** al feed ADS-B remoto (`--net-connector` in `/etc/default/readsb`, sudo interattivo) e apre/indica il tar1090 locale |
| `packetradio map [--port N] [--no-auto]` | avvia la mappa web (Leaflet) con tile **offline** da `maps/`, filtri sorgente + **auto-collect** stazioni |
| `packetradio map layers` | elenca i layer offline rilevati in `maps/` (cartelle XYZ e `*.mbtiles`) |
| `packetradio map download --bbox "W,S,E,N" --zoom 8-12 --source topo\|osm [--out DIR]` | scarica i tile (OpenTopoMap/OSM) in `maps/<source>` per l'uso offline |
| `packetradio map import <file.osm.pbf\|file.mbtiles\|cartella> [--name N]` | **importa/converte** una mappa utente in `maps/` (PBF → tilemaker, MBTiles/cartella → copia) |
| `packetradio map convert-pbf <file.osm.pbf> [--name N]` | converte un **estratto OpenStreetMap PBF** in MBTiles **vettoriale** (tilemaker) |
| `packetradio up <profilo>` | avvia un profilo (`aprs`,`packet2400`,`winlink`,`rns`,`packet`) |
| `packetradio logs --all` | log aggregato di tutte le sorgenti con prefisso |
| `packetradio gen` | crea i file personali **mancanti**; se esistono NON li tocca (importa i valori nel profilo) |
| `packetradio gen --overwrite` | sovrascrive i file esistenti (con backup automatico) |
| `packetradio gen --dry-run` | mostra il diff senza scrivere nulla |
| `packetradio config ...` | mostra/modifica il profilo |
| `packetradio gui` / `tui` | apre la dashboard desktop / terminale |

## GUI desktop (tema cyber) — 4 sezioni

Tema: nero + verde neon `#00ff9c` + arancio fluo `#ff7a00`, font monospace.
Schede **INTERFACCE · TOOLS · MONITOR · CONFIGURAZIONE** (si apre su INTERFACCE); in fondo
il log. In **INTERFACCE**: ogni interfaccia è un **blocco uniforme** (info hardware + pallino
**● in uso da un tool / ○ disponibile / – assente** + pulsanti dedicati): **AUDIO** con hardware
esatto + **RADIO · MODEM (Direwolf)** (DW APRS 1200/2400/TNC 1200/TNC 2400/STOP), **RADIO · RNode**
(**TNC · NORMAL · WIFI · BT** mutuamente esclusive), **GPS** (STATUS/START/STOP/CGPS), **SDR**
(dongle USB **o** SDR esterno/IP, es. `ADSB 192.168.1.23`), **RETE · dispositivi**, **TEST · audio/PTT**.
**TOOLS** è su **due colonne** (sinistra: APRS (IGATE/BEACON RF/DIGIPEAT) · WINLINK · RETICULUM ·
APRS CLIENT · RNODE WiFi; destra: PACKET IP · MODI DIGITALI · SDR (GQRX · RTL433 · DUMP1090 ·
**ADS-B**) · EMERGENZA). Stesso gating della TUI (sotto). In **CONFIGURAZIONE** si configurano
**tutti i parametri delle interfacce**: `rnode.*` (freq/bw/txp/sf/cr, wifi, **bt_pin**) e i
parametri `RNodeInterface` letti da `~/.reticulum/config` (mostrati come riferimento/default).

**MONITOR** (live)
- tail con **colori** (RX verde, TX arancio, errori rossi, info grigie);
  sorgenti selezionabili con i pulsanti **DW · PAT · RNS**; **PAUSA/RIPRENDI**,
  **CLEAR**, **click su una riga = selezione** (evidenziata).

**TOOLS (per categoria)**
- **RADIO PACKET** → Direwolf: **APRS 1200** / **PACKET 2400** / **STOP**.
- **WINLINK** → **Pat** START/STOP.
- **RETICULUM** → **rnsd** START/STOP · **RNS STATUS** · **App Reticulum**: **NOMADNET** ·
  **RNX** · **RNSH** · **RNCP** · **CONTATTI** (le app si aprono in un terminale separato:
  NomadNet, rnx/rnsh/rncp; chiedono destinazione/​comando/file e usano i contatti).
- **APRS CLIENT** → **YAAC** START/STOP.
- **PACKET IP** → **AX25 UP/DOWN**.
- **MODI DIGITALI** (soundcard, stesso Digirig): **FLDIGI · FLMSG · JS8CALL · WSJT-X · FREEDV · QSSTV**
  (se Direwolf usa la scheda audio → avviso "fermalo prima": `core/audio.py`).
- **SDR**: **GQRX** (ricevitore) · **RTL433 / RTL433 STOP** (`rtl_433` sensori ISM 433/868/915,
  output JSON in `/tmp/rtl_433.json`; senza dongle → errore chiaro "device SDR assente").
- **ADS-B** (readsb locale → `/run/readsb/aircraft.json` → **tar1090** locale `http://localhost/tar1090`):
  - **ADS-B 1090** apre il **tar1090 locale** (dongle SDR locale, `readsb.service`);
  - **ADS-B** (feed online) aggiunge `--net-connector <host>,<porta>,<proto>` in `NET_OPTIONS`
    di `/etc/default/readsb` (backup `.bak`, idempotente; **30005 → `beast_in`**, **30003 → `sbs_in`**),
    riavvia `readsb.service` e apre il **tar1090 locale**, che così mostra anche gli aerei del feed
    remoto (niente più collettore net-only separato in `/tmp/readsb-remote`). TUI/GUI usano `sudo -n`:
    se sudo chiede la password il messaggio riporta il comando esatto, oppure in terminale:
    `packetradio adsb-connector [host] [porta] [--proto beast_in|sbs_in]` (sudo interattivo);
  - la **nostra MAPPA** legge **solo** `/run/readsb/aircraft.json` (sorgente unica `ADS-B`,
    aggregata agli APRS) con retry + last-good e cache 20 s dello snapshot APRS (niente flicker).
  - **readsb.service in auto-restart (`Permission denied`)**: il servizio gira come
    **`User=readsb`** mentre udev assegna il dongle al gruppo `kismet` → `sudo reboot` non serve;
    si risolve con **`packetradio adsb-perms`** (regola udev `0bda:283x` → `GROUP="plugdev"`
    + `usermod -aG plugdev readsb` + `udevadm trigger` + restart).
  - **posizione del ricevitore (tar1090)**: tar1090 **non ha** un campo coordinate nella sua
    web UI (il suo default è New York); la posizione arriva da `receiver.json` di readsb, cioè da
    `--lat/--lon`. `packetradio adsb-loc` li scrive in `RECEIVER_OPTIONS` prendendoli da
    `identity.lat/lon` (decimali) o dal QRA `identity.locator` (JN65CO → 45.6042, 12.2083).
    `setup_packet.sh` chiede **QRA + coordinate** all'utente e li salva nel config generale
    (`identity.locator`, `identity.lat`, `identity.lon`), poi esegue `adsb-loc` da solo.
- **Contatti Reticulum**: salvati in `config.json` → `reticulum.contacts` (`name`,`destination`).
  Gestione: pulsante **CONTATTI** (GUI) o CLI `packetradio contacts list|add <nome> <hash>|rm <nome>`.
- **RNS STATUS**: esegue `rnstatus` e mostra l'**output completo** (Shared Instance, interfacce,
  backbone 4242, uptime) + l'**IP dell'RNode WiFi** rilevato sulla LAN
  (porta 7633; l'IP assegnato non è leggibile via `rnodeconf`, solo dal display del RNode,
  dal router, o dalla scansione LAN/ARP).
- **CONFIGURAZIONE → TRASPORTO** ora include `serial_baud`, `rnode_host`, `rnode_port`.
- **ax0 (packet IP)**: pulsanti **UP / DOWN** (chiamano `configs/ax25_up.sh` via sudo) + stato.

**PERIFERICHE (rileva + testa)**
- **RILEVA**: schede audio (`aplay -l`), CM108 GPIO/hidraw (`cm108`), seriali,
  USB radio/TNC (`lsusb`), gruppo `audio`, strumenti.
- **TEST PTT (2s)**: fa trasmettere la radio (HID diretto CM108: report 5 byte
  `[0,0,data,mask,0]`, GPIO3) e **rilascia sempre** il PTT (ON → sleep → OFF in `finally`).
- **PTT OFF**: forza GPIO basso (sblocco d'emergenza se il PTT resta chiuso).
- **TEST AUDIO (1s)**: tono 1 kHz sulla scheda configurata.
- **RNode/Heltec** (`rnodeconf`): **RNODE INFO · RNODE CFG · TNC · NORMAL · WIFI · BT**
  (porta `transport.serial_port`). **TNC/NORMAL/WIFI/BT sono modalità mutuamente esclusive**:
  si attivano/disattivano con un click (ON/OFF), quando una è attiva le altre restano
  disabilitate finché non fai OFF. **BT** = `rnodeconf -b` (ON) / `-B` (OFF) / `-p` (pairing),
  **PIN di pairing 123456** (`rnode.bt_pin` in config). I parametri RNode (freq/bw/txp/sf/cr)
  sono letti da **`~/.reticulum/config`** (`RNodeInterface`) e mostrati in CONFIGURAZIONE
  (TUI) / modificarli in GUI CONFIGURAZIONE o nel file.
  **RNODE WIFI ON**: se SSID/PSK non sono salvati, la GUI **scansiona le reti WiFi**
  (`nmcli`, fallback `iw`/`iwlist`) e chiede **rete + password** (PSK mascherata), poi
  esegue `rnodeconf -w STATION --ssid --psk`. Da CLI: `packetradio rnode wifi-scan`,
  `packetradio rnode wifi-on --ssid X --psk Y`. I segreti sono salvati **cifrati**
  (`enc:…`) in `~/.config/packetradio/config.json` → sezione `rnode` (`wifi_ssid`,
  `wifi_psk`); chiave locale in `~/.config/packetradio/.key` (0600). I valori in chiaro
  preesistenti restano leggibili e vengono cifrati al primo salvataggio.
  **TNC MODE**: la GUI chiede **freq/bw/txp/sf/cr** (precompilati da `rnode.tnc_*`, poi
  salvati) e attiva il TNC in un colpo solo con `rnodeconf --nocheck -T --freq … --bw …
  --txp … --sf … --cr … <porta>` (senza parametri `rnodeconf -T` chiede input e si
  bloccherebbe → ora errore chiaro se mancano). Tutte le chiamate usano `--nocheck`
  (niente check firmware online). CLI: `rnode tnc --freq X --bw Y --txp Z --sf S --cr C`.
  **Default** (se `rnode.tnc_*` vuoti): **freq 869525000 · bw 250000 · txp 14 · sf 9 · cr 5**
  (Meshtastic EU "Medium Fast"). In TUI **TNC MODE** apre un modal per i 5 valori (precompilato);
  in GUI il dialog è precompilato coi default.
  **Display**: il contenuto non è controllabile via `rnodeconf` (solo intensità/rotazione/
  blanking): lo decide il firmware per modalità — NORMAL=info/device check, TNC=airtime,
  WiFi=IP. Per rivedere le info usa **NORMAL**.
  **LEAVE**: su Linux `rnodeconf` non manda il comando LEAVE all'uscita (solo su Windows)
  → il device restava "host connected" (display bloccato su "connesso", niente IP/standby).
  Dopo `-i`/`-N`/`-w` inviamo noi il frame KISS **LEAVE** (`C0 0A FF C0`) via `rnode.leave()`,
  così l'RNode torna libero (info/standby/IP).
  **Transizioni**: `-T` salva + fa **hard_reset** → la seriale USB si **re-enumera** (es.
  `/dev/ttyACM0`→`/dev/ttyACM2`); la porta viene **risolta per VID** (Espressif 303a/FTDI/
  CP210x/CH340) dopo l'attesa del reset, così non serve inseguire il path.
- **GPS (u-blox)**: **GPS STATUS · GPSD START · GPSD STOP · XGPS** (GUI) / **CGPS**.
  **CGPS** (GUI e TUI) apre `cgps` in una **finestra di terminale separata**
  (`x-terminal-emulator` → `gnome-terminal` → `konsole` → `xterm`), così non rovina la
  TUI; se non c'è display/emulatore mostra il comando. `detect` mostra
  tty→VID:PID, RNode e GPS; nota: gpsd va sul tty del GPS (1546), non sul RNode.
- **RETE** (LoRa APRS / ADS-B / RNode / Reticulum / **SDR**): **SCAN RETE** (scoperta pura: KISS :8001,
  AGWPE :8000, SDR rtl_tcp :1234 / spyserver :5555, ADS-B :30003/:30005, RNode :7633, Reticulum :4242,
  web :80/:8080) · **NET** (solo interfacce radio: **configurati + rilevati**, gli host con solo web
  80/8080 = `unknown` sono scartati; riga `IP  porta:ruolo …  [tipo]`, senza `*` né ping) ·
  **SCAN RETE** in TUI/GUI crea una **riga per servizio** con pulsanti **per tipo**: `adsb`→**`USO FEED`**
  (registra la porta dati 30003/30005), `reticulum-tcp`→**`AGGIUNGI RNS`** (aggiunge `TCPClientInterface`
  a `~/.reticulum/config`), `rnode-wifi`→**`AGGIUNGI RNODE`** (`RNodeInterface port=tcp://host`),
  `lora-aprs`→**`APRI WEB`**+**`KISS APRS`**, `direwolf/kiss-tnc/agwpe`→**`PACKET`**,
  `rtl-tcp/spyserver`→**`ATTIVA SDR IP`** · **AGGIUNGI DISP** · **APRI WEB**
  (GUI: apre la web UI del device, es. tar1090; manuale: `nome tipo ip [porta] [web_port]`,
  tipo `lora-aprs|adsb|rnode-wifi|reticulum-tcp`). In TUI: **SCAN RETE · NET**.
  Porte rilevate: **8001** LoRa APRS/Direwolf KISS · **30003/30005** ADS-B ·
  **7633** RNode WiFi (KISS TCP) · **4242** Reticulum TCP (rnsd/transport).
  Dispositivi in `devices` del file unico (auto da scan o manuali).

**CONFIGURAZIONE** — campi raggruppati in sezioni: **IDENTITÀ · AUDIO/PTT ·
TRASPORTO · APRS · PACKET IP · PAT (Winlink) · RETICULUM**
(ognuna con i propri campi e checkbox `aprs.enabled`, `aprs.beacon_rf`,
`winlink.listen_ax25`, `reticulum.enabled`).
- **IDENTITÀ**: `callsign`, `ssid`, `callsign_aprs`, **`locator` (QRA)**, **`lat`/`lon`**
  (decimali, opzionali: se vuoti si ricavano dal QRA). QRA/coordinate servono a mappa,
  distanza/azimut APRS e **posizione del ricevitore ADS-B** (tar1090). Per un utente nuovo:
  `setup_packet.sh` le **chiede** e le salva nel config + esegue `packetradio adsb-loc`;
  in alternativa a mano: `packetradio config set identity.locator JN65CO` poi
  `packetradio adsb-loc` (oppure il pulsante **ADS-B 1090**, che riapplica la posizione a
  readsb se è cambiata).
- **SALVA CONFIG** → `~/.config/packetradio/config.json`;
  **SALVA & RIGENERA** → salva, chiede conferma, **riscrive i file generati**
  (`gen --overwrite`, con backup) e **riavvia Pat** se attivo → applica le modifiche
  (es. `winlink.ssid` → `mycall` di Pat); **IMPORTA DAI FILE** (legge i valori
  esistenti → profilo).

## TUI (Textual) — layout futuristico

Header + **status strip** a due righe distinte:
- `IFACE audio ○ rnode ○ gps ● sdr –` → **hardware**: ● in uso · ○ presente · – assente
- `SERV dw ● pat ○ gpsd ● …` → **servizi**: ● in esecuzione · ○ pronto · – assente
(+ riga `APRS igate/beacon_rf/digipeat`)

4 tab (**INTERFACCE**, **TOOLS**, **MONITOR**, **CONFIGURAZIONE**):
- **INTERFACCE** (due colonne: **sinistra = controlli**, **destra = MAPPA/IMP MAPPA + log**):
  1. **RILEVA (hardware PC · dispositivi LAN/WiFi)** — due pulsanti separati: **RILEVA**
     (hardware locale) e **SCAN RETE** (rete). `SCAN RETE` chiama `network.services(cfg)` e crea
     la sezione **DISPOSITIVI IN RETE**: **un servizio = una riga** (host con più servizi → più
     righe) con info + **pulsanti di gestione** per tipo (`APRI WEB`, `ATTIVA SDR IP`, `RNS`,
     `PACKET`). Es.: `ADSB 192.168.1.23:30005 [APRI WEB]`, `RTL-TCP host:1234 [ATTIVA SDR IP]`,
     `LORA-APRS host:8001 [APRI WEB] [PACKET]`, `RNODE-WIFI host:7633 [RNS]`;
  2. **ogni interfaccia = un blocco uniforme**: `titolo/info hardware` + **pallino**
     (● **in uso da un tool** · ○ disponibile · – assente) + **pulsanti dedicati**:
     - `AUDIO · Digirig [plughw:1,0]` (selettore istanza solo se >1 scheda) + **DIREWOLF**:
       DW 1200 · DW 2400 · DW TNC 1200 · DW TNC 2400 · DW STOP;
     - `RNODE · /dev/ttyACM0 (303a:1001) · <modo> · PIN 123456` + **una riga**: INFO · TNC ·
       NORMAL · WIFI · BT (modalità mutuamente esclusive; **BT** = `rnodeconf -b/-B/-p`);
     - `GPS · /dev/ttyACM1 (1546:01a7)` + STATUS · GPSD START · GPSD STOP · CGPS;
     - `SDR · <dongle USB o device esterno/IP>` (es. `ADSB 192.168.1.23:30005`), solo info;
  3. **TEST audio / PTT** — **PTT TEST · PTT OFF · TONE**.
  Il **pallino** è verde solo se un tool (in TOOLS) sta usando l'interfaccia: audio→Direwolf/modi
  digitali, RNODE→rnsd, GPS→gpsd, SDR→app SDR/ADS-B. Niente toggle di "permesso".
- **TOOLS** in **due colonne** dentro un contenitore **scrollabile** (`#toolsscroll`):
  sinistra = WINLINK · RETICULUM · APRS (**IGATE · BEACON RF · DIGIPEAT**, ognuno con il suo
  pallino, + YAAC) · **RNODE WiFi** (WF SCAN); destra = PACKET IP · MODI DIGITALI ·
  SDR (GQRX · RTL433 · DUMP1090 · **ADS-B**) · EMERGENZA (APRS POS/SOS).
  Etichette corte, righe da 2–3 pulsanti.
- **MONITOR**: righe live colorate (RX verde / TX arancio / errori rossi
  / info grigie), **selezione riga con ↑/↓** (riga in reverse), `spazio` = pausa,
  `c` = clear, `r` = aggiorna, `g` = genera config, `o` = applica
  (`gen --overwrite` + riavvio Pat), `m` = modalità **SELEZIONE**: disattiva il mouse
  e **congela lo schermo** (niente refresh) così selezioni col mouse e incolli col tasto
  centrale; premi `m` di nuovo per riprendere. **STAZ · STAZ AUTO** per la lista
  stazioni APRS (distanza/azimut dal locator).
- **Pulsanti abilitati solo quando ha senso** (vedi "Disponibilità pulsanti" sotto):
  gli **STOP/DOWN** sono cliccabili **solo se il servizio è attivo**, i controlli che
  richiedono un tool attivo (es. fldigi MODO/FREQ/STATO, app Reticulum, PTT/TONE con
  Direwolf attivo) restano spenti altrimenti.
- **CONFIG**: tutti i valori attuali (identità, audio/PTT, trasporto, APRS,
  packet IP, Winlink, Reticulum) **+ sezione INTERFACCE**: quali interfacce sono attive e i
  **parametri RNode letti da `~/.reticulum/config`** (`RNodeInterface`: frequency/bandwidth/
  txpower/spreadingfactor/codingrate/port/enabled), i **default TNC** (869525000/250000/14/9/5),
  il **BT PIN** (123456) e la modalità RNode attuale; nota per modificare il file Reticulum.
  `*** MANCANTE ***` sui campi critici vuoti.

## Callsign / SSID — dove si configurano (tutti nel profilo)

| Identità | Chiave profilo | Esempio | Dove finisce |
|---|---|---|---|
| Nominativo base | `identity.callsign` | `IU3IOK` | `IGLOGIN` APRS, `CALLSIGN` packetnet, Pat (se `winlink.ssid=0`), Reticulum |
| **APRS / TNC Direwolf** | `identity.callsign_aprs` | `IU3IOK-12` | `MYCALL` in `~/direwolf.conf` **e** `direwolf-packet-2400.conf` |
| **Packet IP (ax0)** | `packet_ip.ssid` | `14` | `SSID` in `packetnet.conf` → `ax0` = `IU3IOK-14` |
| **Pat (Winlink)** | `winlink.ssid` | `0` (o es. `10`) | `mycall` in `~/.config/pat/config.json` = `callsign`-`ssid` |
| Reticulum (snippet) | `identity.ssid` | `0` | `ssid` nello snippet Reticulum |

Esempio:
```bash
packetradio config set identity.callsign_aprs IU3IOK-12   # SSID APRS/Direwolf
packetradio config set packet_ip.ssid 14                  # SSID packet IP (ax0)
packetradio config set winlink.ssid 10                    # SSID solo per Pat (0 = nessuno)
packetradio gen --overwrite                               # applica (con backup)
```

## Multilingua (i18n) e tooltip

- Lingue **it / en / ru** con chiavi in `packetradio/locales/{it,en,ru}.json`.
- Lingua da `ui.lang` nel profilo (default `it`); override con `PACKETRADIO_LANG=en`.
- `packetradio lang` mostra la lingua; `packetradio lang en|ru|it` la imposta.
- **GUI**: in alto a destra i pulsanti **IT / EN / RU** (cambio lingua **live**, salvato in
  `ui.lang`) e **ESCI** per chiudere l'app.
- **GUI**: etichette e pulsanti tradotti; le 3 spunte in CONFIGURAZIONE hanno
  **descrizione + tooltip** (`config.aprs_enabled`, `config.winlink_listen_ax25`,
  `config.reticulum_enabled` + `.hint`).
- **TUI**: tab, hint e voci CONFIG tradotte (descrittori per i tre toggle).

## Componenti / Profili / Mappa (v0.2)

- **`core/components.py`**: interfaccia formale `Component` (is_running/start/stop/status/
  config_path/logs) per Direwolf, Pat, rnsd, YAAC, AX.25 → aggiungere backend è incrementale.
- **Profili** (nel file unico, chiave `profiles`): `aprs`, `packet2400`, `winlink`, `rns`,
  `packet` → `packetradio up <profilo>` avvia i componenti elencati.
- **`core/events.py`**: bus pub/sub minimale (`component.started/stopped`, …).
- **`core/network.py`**: probe dispositivi di rete (`devices`: es. LoRa APRS Guzman
  `192.168.1.186` web 80 + KISS TCP 8001) → `packetradio net`.
- **`core/positions.py` + `core/mapserver.py`**: posizioni APRS da Direwolf (log) e LoRa APRS
  (KISS TCP) → **mappa web Leaflet/OSM** con **filtri (checkbox) per sorgente** →
  `packetradio map` (default `http://127.0.0.1:8088/`).
- **`core/check.py` / `core/detect.py`**: validazione pre-avvio e rilevamento periferiche.
- **`core/peripherals.py`**: riconoscimento **robusto** periferiche → per ogni device: class
  (digirig/rnode/gps/…), **vid:pid**, **vendor/product**, **serial**, **by-id persistente**,
  **busy** (processo che la occupa: gpsd/rnsd/…), **firmware** RNode, stato gpsd. Mostrato da
  `packetradio detect` e dalla **RILEVA** in GUI/TUI (card per dispositivo).
- **Test**: `python3 -m unittest discover -s tests -v`.

## Locator, distanza/azimut (v0.2.1)

- **`core/locator.py`**: `maidenhead_to_latlon()` (4/6/8 caratteri, centro del grid),
  `latlon_to_maidenhead()`, `distance_km()` (haversine), `bearing_deg()`, `cardinal()`
  (rosa dei 16 venti), `origin(cfg)` = centro di `identity.locator`, `rel(home, lat, lon)`,
  `fmt_rel()`, `sort_by_distance()`.
- **Lista stazioni** (TUI `STAZ`, GUI `STAZIONI`): colonna **distanza + azimut**
  (`2.7km  88° E`) rispetto al locator dell'operatore, ordinata per distanza.
  Se `identity.locator` e' vuoto la lista resta senza distanze (avviso in TUI).

## fldigi via XML-RPC (v0.2.1)

- **`core/fldigi.py`**: `status()`, `set_mode()`, `set_freq()`, `parse_freq()`,
  `format_freq()`, `COMMON_MODES`. Client XML-RPC con **timeout** (3 s) su
  `http://<fldigi.rpc_host>:<fldigi.rpc_port>/RPC2` (default `127.0.0.1:7362`).
- In fldigi va **abilitato il server XML-RPC**: `Configura → Misc → XML-RPC server`
  (oppure avvio con `fldigi --xmlrpc-port 7362`).
- **GUI** (TOOLS → MODI DIGITALI): **FLDIGI MODO · FLDIGI FREQ · FLDIGI STATO**
  (i valori sono precompilati da `fldigi.mode` / `fldigi.freq` e salvati nel profilo).
  **TUI** (TOOLS): gli stessi tre pulsanti (modal `Ask`).
- **Config**: sezione `fldigi` (`rpc_host`, `rpc_port`, `mode`, `freq`).

## Winlink: ICS-213 + `pat connect` rapido (v0.2.1)

- **`core/winlink.py`**:
  - `ics213_text()` / `build_ics213()` → form **ICS-213 General Message** (campi 1..7)
    salvato in `~/.local/state/packetradio/winlink/ICS213-<data>.txt` (mai overwrite);
  - `compose()` → `pat compose -s <ogg> [-a <file>] <dest>` con **corpo da stdin**
    (Pat: «con opzioni legge il messaggio da stdin», quindi funziona non interattivo);
    il messaggio finisce nella **outbox** di Pat (`~/.local/share/pat/mailbox/<CALL>/out/`);
  - `connect()` → `pat connect ax25:///RMCALL` (o alias, es. `telnet`);
  - `rms()` → `pat rmslist -m ax25 -b 2m`;
  - `send_ics213()` → form + outbox + (opzionale) connect, in un colpo solo.
  Tutte le chiamate usano `GZIP_EXPERIMENT=0` (evita il "Bad checksum" del gzip
  sperimentale di Pat).
- **GUI** (TOOLS → WINLINK): **ICS-213** apre il form (TO / SUBJECT / MESSAGE,
  checkbox "allega il file del form") con **OUTBOX** e **OUTBOX + CONNECT**;
  **APRI WEB** apre la web UI di Pat (`http://127.0.0.1:8080`, dove si fa Connect/Sessioni).
- **TUI** (TOOLS → WINLINK): **ICS-213** (tre modal: destinatario, oggetto, testo) e **APRI WEB**
  (web UI Pat su `http://127.0.0.1:8080`). Il comando CLI `packetradio winlink connect <rms>`
  resta per uso avanzato.
- **Config**: `winlink.gateway` (nominativo RMS o URL), `winlink.alias` (es. `telnet`),
  `winlink.connect_timeout` (default 240 s).

## Istanza Direwolf ↔ porta KISS (v0.2.1)

- `process.dw_instance(cfg)` = indice dell'interfaccia **audio** selezionata
  (`iface_sel.audio`); `process.dw_ports(cfg)` → `(8001+2N, 8000+2N)`;
  `process.kiss_port(cfg)` = porta KISS dell'istanza selezionata (resta il valore del
  profilo se il KISS e' **seriale** o **remoto**, host ≠ localhost).
- Usata da: `start_direwolf()` (istanza automatica), `packetnet.conf` generato
  (`KISS_PORT`), `start_tncattach()` (`-P`), `ax25 up/down` (sync del profilo prima
  dell'up) e `status` (`kiss_port` / `agwpe_port` nel JSON).

## Mappa offline: Leaflet locale, `maps/`, MBTiles, TopoMap (v0.2.2)

- **Leaflet in locale**: `packetradio/static/leaflet.{js,css}` (1.9.4, MIT) serviti dal
  mapserver su `/leaflet.js` e `/leaflet.css` → **nessuna CDN**, la mappa si apre anche
  senza internet (prima usava `unpkg.com`).
- **Cartella mappe**: `maps/` nel progetto (in `.gitignore`: dati grandi, non vanno in git;
  `map_maps_dir` per cambiarla). **Auto-scan**: ogni sottocartella con tile
  `{z}/{x}/{y}.png` e ogni `*.mbtiles` diventa un **layer** (nome = cartella/file).
  In alternativa lista esplicita in `map_layers`.
- **`core/tiles.py`**:
  - `DirSource` → cartelle slippy XYZ (tollera lo **zero-padding**: `06/30/29.png`
    trovato anche chiedendo `6/30/29.png`);
  - `MBTilesSource` → `.mbtiles` via `sqlite3` (stdlib) con **flip Y** TMS→XYZ
    (`y_tms = (1<<z)-1-y`) e `Content-Type` da `metadata.format`;
  - `layers()`, `layers_info()`, `get_tile()`, `latlon_to_tile()`, `tiles_for_bbox()`,
    `parse_bbox()`, `parse_zooms()`, `download()`.
- **Endpoint**: `GET /tiles/<layer>/<z>/<x>/<y>.png` (404 se tile/layer mancante),
  `GET /leaflet.js|/leaflet.css`, `GET /meta.json` ora con `layers`, `default_layer`,
  `online_fallback`, `topomap`, `base` (`offline`/`online`), `maps_dir`.
- **UI**: selettore strati (in alto a destra) con i layer **offline** (`OFF · nome`) +
  **OSM (online)** se `map_online_fallback` + **OpenTopoMap (online)** se `map_topomap`;
  default = primo layer offline (o `map_default_layer`), indicatore `offline/online`
  nel pannello; attribuzioni corrette (OSM ODbL, OpenTopoMap CC-BY-SA).
- **Download**: `packetradio map download --bbox "11.5,44.5,13.5,46.5" --zoom 8-12 --source topo`
  → salva in `maps/topo/` (o `maps/osm/`, o `--out`), salta i tile già presenti
  (riprendibile), `--throttle` (default 0.2 s) e `--max-tiles` come limiti di sicurezza;
  a fine download il layer appare da solo (auto-scan). **Policy**: OpenTopoMap/OSM sono
  per uso personale, con attribuzione e senza download massivi.
- **Config**: `map_maps_dir`, `map_layers`, `map_default_layer`, `map_online_fallback`,
  `map_topomap`.
- **Mappe già presenti nel repo di lavoro** (copiate, non versionate): `maps/OSMTiles`
  (XYZ, zoom 0–18) e `maps/OSM-OpenCPN2-Adria.mbtiles` (nautica Adriatico, zoom 10–18,
  114k tile).

## Mappe PBF OpenStreetMap → tile vettoriali + importa/conversione (v0.2.3)

- **Perché serve una conversione**: un `*.osm.pbf` (estratto OSM, es. `italy-*.osm.pbf`
  da Geofabrik) contiene **dati vettoriali grezzi**, non tile: Leaflet non può usarlo
  direttamente. Va convertito in tile.
- **Conversione**: `tilemaker` (binario singolo, nessun database) →
  `maps/<nome>.mbtiles` **vettoriale** (`format: pbf`).
  Installazione: `sudo apt install tilemaker` (Ubuntu/Debian; il pacchetto fornisce
  `config-openmaptiles.json` + `process-openmaptiles.lua`, usati in automatico).
  Comando: `packetradio map convert-pbf maps/italy-261231.osm.pbf --name italy`
  (usa `--store` su disco per non saturare la RAM; log in
  `~/.local/state/packetradio/tilemaker-<nome>.log`).
- **Importa (formati utente)**: `packetradio map import <sorgente>` capisce da solo:
  - `*.osm.pbf` / `*.pbf` → converte con tilemaker;
  - `*.mbtiles` (raster **o** vettoriale) → copia in `maps/`;
  - cartella con tile `{z}/{x}/{y}.png` → copia in `maps/<nome>/`.
  **Pulsanti**: GUI → *RETE · dispositivi* → **IMPORTA MAPPA** (file) e **IMP. CARTELLA**;
  TUI → INTERFACCE → **IMP MAPPA** (chiede il percorso). Al termine il layer è
  disponibile subito (auto-scan di `maps/`).
- **Tile vettoriali nel browser**: vendored `leaflet.vectorgrid.js`;
  `L.vectorGrid.protobuf()` per i layer `format: pbf` con stile di default
  (acqua/strade/edifici/confini…) e fallback generico; i layer raster restano
  `L.tileLayer`. `Content-Type: application/vnd.mapbox-vector-tile`.
- **Convenzione Y**: `MBTilesSource` supporta `tms` (spec) e `xyz` (tilemaker), con
  **auto-rilevamento** dai `bounds` del file e override per layer
  (`map_layers: [{"name": ..., "type": "mbtiles", "path": ..., "y_scheme": "xyz"}]`).
- **bbox per tilemaker**: se il PBF non ha il bounding box nell'header (es. estratti con
  `osmium extract`) il wrapper lo ricava da solo con `osmium fileinfo` (`header.boxes` →
  `data.bbox`) e lo passa come `--bbox`; in alternativa `--bbox "minlon,minlat,maxlon,maxlat"`.
  `osmium-tool` è opzionale (`sudo apt install osmium-tool`), utile anche per ritagliare
  un estratto più piccolo: `osmium extract -b 12.35,41.80,12.65,42.00 -o roma.osm.pbf italy.osm.pbf`.
- **Endpoint tile**: `/tiles/<layer>/<z>/<x>/<y>.(png|jpg|webp|pbf|mvt)`; `/meta.json`
  indica `vector: true` e l'URL `.pbf` per i layer vettoriali.
- **Oltre il maxzoom nativo**: i layer espongono `minzoom`/`maxzoom` dal file e la mappa li usa
  come `minNativeZoom`/`maxNativeZoom` (Leaflet scala l'ultimo livello: con tilemaker
  `maxzoom 14`, zoomando oltre si ingrandisce il livello 14 invece di una pagina vuota).

## Disponibilità pulsanti (v0.2.8) — unica fonte di verità

`core/availability.py`:
- `actions(cfg, st=None)` → per **ogni** azione uno stato `absent` (disabilitato) /
  `ready` (cliccabile) / `active` (cliccabile + verde).
- `iface_devices(cfg, st=None)` → **hardware per interfaccia**: `instances` (una per
  scheda/dongle/porta con **label esatta**: `Digirig [plughw:1,0]`, `/dev/ttyACM0 (303a:1001)`,
  `/dev/ttyACM1 (1546:01a7)`, `0bda:2838 Realtek …`), `selected` (istanza scelta, `iface_sel`),
  `present`, `running` (in uso).
- `BUTTON_ACTIONS` = tabella condivisa **id pulsante → chiave azione** (TUI); la GUI usa le
  stesse chiavi come `akey`.

Ogni interfaccia ha un'**attivazione** (`interfaces.audio|rnode|gps|sdr`, pulsante **ATTIVA/SPEGNI**
nel blocco; per i dispositivi di rete `net_active`): se non è attivata, i **pulsanti dei suoi tool
sono assenti**. Il **pallino** dell'interfaccia riflette l'attivazione nell'app:
**● attiva · ○ disponibile · – assente** (i processi di sistema esterni non lo colorano).
I **pulsanti dei tool** diventano **verdi pieni (`b-on`, arancio)** quando il processo è in
esecuzione (`pgrep`), altrimenti neutri (`b-ready`).

Regole:
- **Start** (`dw_aprs`/`dw_2400`/`dw_tnc1200`/`dw_tnc2400`, `pat`, `rnsd`, `yaac`, app
  soundcard, SDR, `rnode_*`, `gpsd`, `ax25`, `tncattach`, APRS `igate`/`beacon_rf`/`digipeat`):
  disponibili se hardware/precondizioni ok; `active` (verde) quando il servizio gira.
- **STOP / DOWN** (`dw_stop`, `pat_stop`, `rnsd_stop`, `yaac_stop`, `rtl433_stop`,
  `dump1090_stop`, `gpsd_stop`, `ax25_down`, `tncattach_down`): cliccabili **solo se il
  servizio è attivo** (restano neutri: il verde resta sull'avvio).
- **Controlli che richiedono il tool attivo**: `fldigi_ctl` (MODO/FREQ/STATO) solo con fldigi
  in esecuzione; `rnsd_apps` (NomadNet/RNX/RNSH/RNCP) solo con rnsd attivo; `pat_connect` /
  `winlink_ics213` con Direwolf attivo; `rnode_info` / `rnode_wifi_off` con RNode presente.
- **Test audio/PTT**: `ptt_test` e `tone_test` cliccabili con scheda/PTT presenti (CM108)
  **anche con Direwolf attivo**; `ptt_off` sempre disponibile (sblocco d'emergenza).
- **Interfacce** (`iface_devices`): pulsanti `AUDIO n` / `SDR n` con l'hardware esatto;
  verde = istanza **selezionata**; `RNODE`/`GPS` mostrano **tty + VID:PID** (o `assente`).
- **Sempre attivi**: RILEVA, SCAN RETE, WF SCAN, MAPPA, IMP MAPPA, NET, CONTATTI,
  monitor (PAUSA/CLEAR/sorgenti), STAZ/STAZ AUTO, APRS POS/SOS (emergenza), GPS STATUS.

**Come si leggono i 3 stati nella TUI** (classi CSS `b-on` / `b-ready` / `:disabled`):
- **verde pieno** (`b-on`) = servizio in esecuzione / istanza selezionata;
- **neutro** (`b-ready`) = disponibile/cliccabile;
- **grigio scuro** (`:disabled`) = assente/non cliccabile.
Il **focus** (click) **non cambia il colore**: Textual di default usa `text-style: reverse`
sul focus → qui è forzato a `bold` con `background-tint: transparent`. Per i servizi in
esecuzione il verde sta sul pulsante di **avvio**; lo **STOP** è cliccabile ma neutro.

## Prossimi passi (roadmap)
- Wizard guidato primo avvio (dati + scelta periferica).
- Pulsanti AX.25/IP (up/down) tramite runner privilegiato (sudoers dedicato).
- Config Reticulum completa (interfacce RNode WiFi/seriale), log viewer avanzato.
- Pacchetto/termux: installazione TUI su Android.
