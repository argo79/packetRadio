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

## Da fare (prossimo)
1. Distanza/bearing nella lista stazioni TUI (dal locator).
2. fldigi XML-RPC (cambio modo/freq da GUI).
3. Winlink: form/ICS-213 + `pat connect` rapido.
4. Rifiniture UI mappa (integrazione grafica), auto-collect stazioni.
5. tncattach/ax25 legati all'istanza selezionata (porta KISS dell'istanza).

## Test / smoke
```
python3 -m compileall -q packetradio
python3 -m unittest discover -s tests          # 7 test
 timeout 5 python3 -m packetradio gui           # rc 124 = ok
timeout 6 script -qc 'packetradio-tui' /dev/null  # nessun Traceback
```
Regole: non fare overwrite dei config personali; sempre **commit + push** dopo i test.
