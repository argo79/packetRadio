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
pipx install -e .            # oppure: python3 -m pip install --user -e .
```
Dipendenze:
- **GUI**: Tkinter (`sudo apt install python3-tk`) — nessun'altra dipendenza.
- **TUI**: `pipx install textual` (opzionale; su Termux: `pip install textual`).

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

`gen` scrive (compatibili con gli script esistenti):
`~/direwolf.conf`, `configs/direwolf-packet-2400.conf`, `configs/packetnet.conf`,
`~/.config/pat/config.json`, `configs/reticulum-kiss-interface.txt`.
```bash
python3 -m packetradio gen
```
(override del repo per test: `PACKETRADIO_ROOT=/tmp/x`).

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
| `packetradio gen` | rigenera i config personali dal profilo |
| `packetradio config ...` | mostra/modifica il profilo |
| `packetradio gui` / `tui` | apre la dashboard desktop / terminale |

## GUI desktop (tema cyber) — 3 sezioni

Tema: nero + verde neon `#00ff9c` + arancio fluo `#ff7a00`, font monospace.
In alto le schede **TOOLS · PERIFERICHE · CONFIGURAZIONE**; in fondo il log.

**TOOLS (avvia/ferma)**
- **Direwolf** con scelta esplicita della modalità: pulsanti **APRS 1200** e
  **PACKET 2400** (+ **STOP**). LED stato: AGWPE:8000, KISS:8001.
- **Pat** (Winlink), **rnsd** (Reticulum), **YAAC**, con START/STOP e LED.
- **ax0** (packet IP) stato indirizzo.

**PERIFERICHE (rileva + testa)**
- **RILEVA**: schede audio (`aplay -l`), CM108 GPIO/hidraw (`cm108`), seriali
  (`/dev/ttyUSB*`/`ttyACM*`), USB radio/TNC (`lsusb`), gruppo `audio`, strumenti.
- **TEST PTT (2s)**: fa trasmettere la radio (HID diretto CM108: report 5 byte
  `[0,0,data,mask,0]`, GPIO3) e **rilascia sempre** il PTT (ON → sleep → OFF in `finally`).
- **PTT OFF**: forza GPIO basso (sblocco d'emergenza se il PTT resta chiuso).
- **TEST AUDIO (1s)**: tono 1 kHz sulla scheda configurata (`aplay`).
- Riga riepilogo: scheda, modem, PTT, trasporto.

**CONFIGURAZIONE**
- Form modificabile (nominativo, ssid, locator, passcode, scheda audio, modem,
  PTT, hidraw, trasporto, IP/subnet/ssid/peer, engine/agwpe Pat, ecc. + checkbox
  `aprs.enabled`, `winlink.listen_ax25`, `reticulum.enabled`).
- **SALVA CONFIG** → `~/.config/packetradio/config.json`; **GENERA FILE** → riscrive
  i file personali dal profilo.

Lo stato si aggiorna ogni 1.5 s; l'avvio di Pat usa `GZIP_EXPERIMENT=0`.

## TUI (Textual)

Stessa dashboard in terminale: Start/Stop per tool, **DW 1200** / **DW 2400**,
**PTT TEST**, **PTT OFF**, **PERIF** (rileva); `[q]` esci · `[r]` aggiorna · `[g]` rigenera config.

## Prossimi passi (roadmap)
- Wizard guidato primo avvio (dati + scelta periferica).
- Pulsanti AX.25/IP (up/down) tramite runner privilegiato (sudoers dedicato).
- Config Reticulum completa (interfacce RNode WiFi/seriale), log viewer avanzato.
- Pacchetto/termux: installazione TUI su Android.
