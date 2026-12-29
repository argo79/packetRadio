# packetRadio — toolkit packet radio su Linux

Strumenti e configurazioni per operare in packet radio (APRS, AX.25, Reticulum via KISS, Winlink/Pat, IP over packet) con un'interfaccia audio USB (es. Digirig Lite/Mobile) su Linux.

## Contenuto

- `setup_packet.sh` — installer: direwolf, ax25-tools, soundmodem, linpac, socat, pat, tncattach, qttermtcp, Reticulum (`rns`), YAAC (+Java), regola udev PTT, launcher `start_packet`.
- `configs/direwolf.conf` — configurazione Direwolf (PTT CM108, 1200 baud, iGate APRS, KISS 8001, AGWPE 8000).
- `configs/start_packet.sh` — avvia Direwolf + bridge `socat` (libera la scheda audio da PipeWire/PulseAudio), attende la porta KISS, log in `/tmp/direwolf-$USER.log`.
- `configs/pat-config.json` — configurazione Pat (Winlink) via AGWPE.
- `configs/reticulum-kiss-interface.txt` — interfaccia `AX25KISSInterface` per Reticulum (da aggiungere a `~/.reticulum/config`).
- `configs/99-digirig-lite.rules` — regola udev per l'accesso HID al PTT.
- `configs/mcast_test.py` — test multicast IPv4 sull'interfaccia `tnc0` (tncattach in modalità ethernet/TAP).
- `direwolf.conf.example` — esempio di configurazione.

## Avvio rapido

```bash
bash setup_packet.sh        # installa tutto (chiede sudo)
# collega l'interfaccia audio, individua la scheda (aplay -l), aggiorna ADEVICE in ~/direwolf.conf
start_packet                # avvia Direwolf + bridge; log: /tmp/direwolf-<user>.log
```

## Note

- **PTT CM108** (GPIO3 del CM108, Digirig Lite/Mobile): in `direwolf.conf` → `PTT CM108`.
- **1200 baud AFSK**; per il 9600 serve una radio con porta dati 9600 completa (discriminatore + modulatore).
- **IP su radio (ethernet/TAP)**: `sudo tncattach -T -H localhost -P 8001 --ethernet --mtu 576 --noipv6 --ipv4 <ip>/24 -s <CALLSIGN> -t 600 -v`
- **APRS iGate**: `IGSERVER euro.aprs2.net` + `IGLOGIN <CALLSIGN> <passcode>`.

## Packet radio / AMPRNet (IP su AX.25)

- `configs/packetnet.conf.example` — **template** dei parametri del link IP (nominativo/SSID, IP nodo, subnet, peer, `BAUD="auto"` = rilevato dal `MODEM` di Direwolf, tempi TX, `FILTER_MULTICAST`). Copialo in `configs/packetnet.conf` e metti i **tuoi** valori (è in `.gitignore`).
- `configs/ax25_up.sh` — `sudo configs/ax25_up.sh [up|down]`: legge `packetnet.conf`; `socat` PTY + `kissattach` → interfaccia AX.25 `ax0` col tuo IP; applica i tempi TX via `kissparms` (CRC none + TXDELAY/TXTAIL/PERSIST/SLOTTIME) e il **filtro rumore** (multicast/broadcast/IPv6 in uscita: default ON, `FILTER_MULTICAST=0` per disattivarlo); ARP statica opzionale (`PEER_CALLSIGN`).
- `configs/direwolf-packet-2400.conf` — Direwolf in `MODEM 2400` (QPSK) per la modalità packet 2400, senza iGate.

Flusso d'uso:
- **1200 baud**: `~/direwolf.conf` (APRS 1200, stessa radio) + `sudo configs/ax25_up.sh`.
- **2400 baud**: `direwolf -c configs/direwolf-packet-2400.conf` (radio su 144.300) + `sudo configs/ax25_up.sh`.

Note: nessun gateway/tunnel AMPRNet (solo RF); 2400 QPSK è audio → ok col Digirig. Per riabilitare multicast/broadcast (es. `mcast_test.py`) metti `FILTER_MULTICAST=0`.
