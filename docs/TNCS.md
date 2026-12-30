# TNC / dispositivi supportati

Come collegare i vari TNC al toolkit (Direwolf, Pat, AX.25/IP, APRS).

## Riepilogo

| Dispositivo | Tipo | A cosa serve | Come si collega |
|---|---|---|---|
| **Direwolf + Digirig Lite/Mobile + radio** (Baofeng…) | TNC **audio** (software) | APRS 1200, packet IP 1200/2400, Winlink | AGWPE `:8000`, KISS `:8001` |
| **Heltec APRS-LoRa** (firmware aprs-lora) | TNC **LoRa** | APRS su LoRa (beacon/iGate) | porta KISS del firmware (USB/WiFi) |
| **RNode (Reticulum)** | TNC LoRa/packet | **Reticulum** (WiFi/seriale) e **TNC KISS seriale** | `~/.reticulum/config` o seriale KISS |
| **Mobilinkd TNC4** | TNC audio AFSK | packet/APRS 1200, Winlink | KISS seriale |

## Direwolf + Digirig + radio (pronto all'uso)
- `start_packet` → Direwolf (AGWPE 8000, KISS 8001).
- APRS: `~/direwolf.conf` (iGate + beacon). Packet IP: `ax25_up.sh` (1200/2400).
- Winlink: `configs/pat-setup.sh` → scelta **1) ax25+agwpe**.
- PTT CM108 (GPIO3 del Digirig), 1200 AFSK (Baofeng) o 2400 QPSK (radio adeguate).

## TNC KISS seriale (Mobilinkd, RNode in seriale, Heltec seriale)
- **Pat/Winlink**: `configs/pat-setup.sh` → **2) ax25+serial-tnc** (indica porta e baud).
- **Packet IP/AX.25** in `configs/packetnet.conf`:
  ```bash
  KISS_MODE="serial"
  KISS_SERIAL="/dev/ttyACM0"
  KISS_BAUD="115200"
  BAUD="1200"        # baud RF del TNC (non "auto": non c'e' Direwolf da interrogare)
  ```
  poi `sudo configs/ax25_up.sh`.

## Heltec APRS-LoRa (firmware LoRa APRS)
- È un **TNC LoRa per APRS**, NON un TNC audio/AX.25: serve per l'**APRS su LoRa**
  (beacon, ripetitore/iGate), non per l'IP-over-AX.25 né per Winlink.
- Espone una porta **KISS** (USB/Bluetooth/WiFi a seconda del firmware): la puoi usare
  con un client APRS (es. YAAC collegato al KISS seriale) oppure con le funzioni
  beacon/iGate del firmware stesso.
- Il "rate" è quello **LoRa** del firmware/rete, non 1200/2400 AFSK.

## RNode (Reticulum)
- **Reticulum** (LoRa/packet) — già in `~/.reticulum/config` come `RNodeInterface`:
  - via **WiFi** (modalità RNode TCP): `port = tcp://<ip-del-rnode>`
  - via **seriale**: `port = /dev/ttyUSBx`
- **Come TNC KISS seriale** (packet/Pat): mettilo in modalità KISS seriale e usalo come
  "TNC seriale" (vedi sopra): `pat-setup.sh` → `ax25+serial-tnc`, oppure
  `ax25_up.sh` con `KISS_MODE="serial"`.

## Note
- Il baud RF dei TNC **LoRa** (Heltec/RNode) non è 1200/2400 AFSK: è il rate LoRa del
  dispositivo/rete (gestito dal dispositivo).
- AGWPE/KISS su TCP non hanno autenticazione: usali solo su rete fidata.
