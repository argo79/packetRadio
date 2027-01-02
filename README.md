# packetRadio — toolkit packet radio su Linux

Strumenti e configurazioni per operare in packet radio (APRS, AX.25, Reticulum via KISS, Winlink/Pat, IP over packet) con un'interfaccia audio USB (es. Digirig Lite/Mobile) su Linux.

## Come funziona (template → file personali)

Nel repo ci sono **solo script generici e template `*.example`**. Al primo avvio `setup_packet.sh` **crea i file personali dai template** e ti dice di modificarli con i **tuoi** dati (nominativo, IP, coordinate, passcode…). I file personali sono in **`.gitignore`** → un `git pull` non li tocca mai.

- **Nel repo (generici):** gli script + i template `configs/*.example`.
- **Personali (in home, FUORI dal repo):** `~/direwolf.conf`, `~/.config/packetradio/{packetnet.conf, direwolf-packet-2400.conf, reticulum-kiss-interface.txt}`, `~/.config/pat/config.json`.

## Contenuto

- `setup_packet.sh` — installer: direwolf, ax25-tools, soundmodem, linpac, socat, pat, tncattach, qttermtcp, Reticulum (`rns`), YAAC (+Java), regola udev PTT, launcher `start_packet`, e **creazione dei config personali dai template**.
- `configs/start_packet.sh` — avvia Direwolf + bridge `socat` (libera la scheda audio da PipeWire/PulseAudio), attende la KISS, log in `/tmp/direwolf-$USER.log`; opzioni `--packet2400`, `--conf`, `--rns`, `--pat`, `-h`.
- `configs/ax25_up.sh` — `sudo configs/ax25_up.sh [up|down]`: link IP su AX.25 (`ax0`) da `packetnet.conf` (kissattach + tempi TX + filtro rumore + tuning ARP).
- `configs/mcast_test.py` — test multicast IPv4 (tncattach ethernet/TAP).
- `configs/99-digirig-lite.rules` — regola udev HID PTT.
- `configs/pat-setup.sh` — setup interattivo di Pat (dati + periferica/trasporto → `~/.config/pat/config.json`).
- `configs/pat-check.sh` — diagnosi rapida Pat+Direwolf (config, processi, AGWPE 8000, listener, log).
- `packetradio/` — **packetRadio Control** (app di controllo): core Python + CLI + TUI + GUI desktop cyber. Vedi [`docs/CONTROL.md`](docs/CONTROL.md).
- **Template** (copiati al primo avvio): `configs/*.example` (direwolf, direwolf-packet-2400, packetnet, pat-config, reticulum-kiss-interface).

## Avvio rapido

```bash
bash setup_packet.sh        # installa tutto + crea i config dai template (chiede sudo)
bash setup_packet.sh --upgrade   # aggiorna il sistema (apt-get update + upgrade) e poi installa
# modifica i TUOI valori: ~/direwolf.conf (MYCALL, ADEVICE), configs/packetnet.conf (IP/callsign), ...
start_packet                # avvia Direwolf + bridge; log: /tmp/direwolf-<user>.log
```

## packetRadio Control (dashboard app)

App di controllo unica (core Python + CLI + TUI + GUI desktop tema cyber):

```bash
python3 -m packetradio gui      # dashboard desktop (Tkinter, verde/arancio neon)
python3 -m packetradio tui      # TUI terminale (serve: pipx install textual)
python3 -m packetradio status   # stato componenti (direwolf, pat, ax0, rnsd, yaac)
python3 -m packetradio config init && python3 -m packetradio gen   # profilo unico -> config personali
python3 -m packetradio config set identity.locator JN65CO   # QRA (o coordinate: identity.lat / identity.lon)
python3 -m packetradio adsb-loc                              # posiziona readsb/tar1090 (--lat/--lon)
python3 -m packetradio map      # mappa web APRS (tile offline, auto-collect, km/azimut dal locator)
python3 -m packetradio map layers               # mappe offline in maps/ (cartelle XYZ e *.mbtiles)
python3 -m packetradio map download --bbox "11.5,44.5,13.5,46.5" --zoom 8-12 --source topo
python3 -m packetradio fldigi status            # fldigi via XML-RPC (modo/frequenza)
python3 -m packetradio winlink ics213 --to RMCALL --msg "testo" --send   # form ICS-213 + invio
```

**Mappa offline**: `maps/` nel progetto (in `.gitignore`) viene scansionata in automatico —
cartelle di tile `{z}/{x}/{y}.png` e file `*.mbtiles` diventano strati selezionabili;
Leaflet è servito in locale, quindi la mappa funziona senza internet. `map download` scarica
i tile (OpenTopoMap/OSM) direttamente in `maps/`.

**Mappe PBF (OpenStreetMap)**: un `*.osm.pbf` (es. estratto Geofabrik) si converte in tile
vettoriali con **tilemaker** (`sudo apt install tilemaker`):

```bash
python3 -m packetradio map import italy-261231.osm.pbf --name italy   # PBF -> maps/italy.mbtiles (vettoriale)
python3 -m packetradio map import altra-mappa.mbtiles                 # MBTiles -> copia in maps/
python3 -m packetradio map import ~/tiles/XYZ                         # cartella tile -> copia in maps/
```
In GUI: **IMPORTA MAPPA** / **IMP. CARTELLA** (tab RETE); in TUI: **IMP MAPPA**. I layer
vettoriali (`format=pbf`) vengono disegnati con Leaflet.VectorGrid, i raster con Leaflet.
Dettagli: [`docs/CONTROL.md`](docs/CONTROL.md).

## Note

- **PTT CM108** (GPIO3 del CM108, Digirig Lite/Mobile): in `direwolf.conf` → `PTT CM108`.
- **1200 baud AFSK**; per il 9600 serve una radio con porta dati 9600 completa (discriminatore + modulatore).
- **IP su radio (ethernet/TAP)**: `sudo tncattach -T -H localhost -P 8001 --ethernet --mtu 576 --noipv6 --ipv4 <ip>/24 -s <CALLSIGN> -t 600 -v`
- **APRS iGate**: `IGSERVER euro.aprs2.net` + `IGLOGIN <CALLSIGN> <passcode>`.

## Packet radio / AMPRNet (IP su AX.25)

- `configs/packetnet.conf.example` — **template** dei parametri del link IP (nominativo/SSID, IP nodo, subnet, peer, `BAUD="auto"` = rilevato dal `MODEM` di Direwolf, tempi TX, `FILTER_MULTICAST`). Copialo in `configs/packetnet.conf` e metti i **tuoi** valori (è in `.gitignore`).
- `configs/ax25_up.sh` — `sudo configs/ax25_up.sh [up|down]`: legge `packetnet.conf`; `socat` PTY + `kissattach` → interfaccia AX.25 `ax0` col tuo IP; applica i tempi TX via `kissparms` (CRC none + TXDELAY/TXTAIL/PERSIST/SLOTTIME) e il **filtro rumore** (multicast/broadcast/IPv6 in uscita: default ON, `FILTER_MULTICAST=0` per disattivarlo); ARP statica opzionale (`PEER_CALLSIGN`).
- `configs/direwolf-packet-2400.conf.example` — template Direwolf `MODEM 2400` (QPSK) packet, no iGate (creato in `configs/direwolf-packet-2400.conf` al primo avvio).

Flusso d'uso:
- **1200 baud**: `start_packet` (APRS 1200, stessa radio) + `sudo configs/ax25_up.sh`.
- **2400 baud**: `start_packet --packet2400` (radio su 144.300) + `sudo configs/ax25_up.sh` (auto-rileva 2400).

Note: nessun gateway/tunnel AMPRNet (solo RF); 2400 QPSK è audio → ok col Digirig. Per riabilitare multicast/broadcast (es. `mcast_test.py`) metti `FILTER_MULTICAST=0`.

## Winlink / Pat (email su packet)

- Guida completa: [`docs/WINLINK.md`](docs/WINLINK.md).
- Dispositivi/TNC (Direwolf+Digirig, Heltec APRS-LoRa, RNode, TNC seriali): [`docs/TNCS.md`](docs/TNCS.md).
- `setup_packet.sh` installa `pat` e crea `~/.config/pat/config.json` dal template `configs/pat-config.json.example`.
- Config: **`configs/pat-setup.sh`** (interattivo: chiede i tuoi dati e la periferica) oppure `pat configure`; imposta `mycall`, `secure_login_password`, `locator`. Per Direwolf: `ax25.engine = "agwpe"` → `localhost:8000`.
- Uso: `pat http` (web UI su http://localhost:8080), `pat rmslist -m ax25 -b 2m`, `pat connect ax25:///RMCALL`.
- `start_packet --pat` avvia anche la web UI di Pat.
