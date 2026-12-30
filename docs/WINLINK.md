# Winlink con Pat (packet radio)

Guida per usare **Pat** (client Winlink open-source) su packet radio, sopra **Direwolf**.

## Come si collega

Pat **non** pilota la radio: si appoggia all'**AGWPE di Direwolf** (porta 8000), che
modula in packet sulla radio. Servono quindi:

1. **Direwolf attivo** (AGWPE su `localhost:8000`) → vedi `start_packet`.
2. `ax25.engine = "agwpe"` nella config di Pat (già così nel template).
3. Un **RMS gateway** Winlink in zona (stessa frequenza in cui trasmette la radio).

## Configurazione (una tantum)

Al primo avvio `setup_packet.sh` crea `~/.config/pat/config.json` dal template
`configs/pat-config.json.example`. Poi imposta i tuoi dati, in uno dei due modi:

- **`pat init`** — setup interattivo (verifica anche l'account Winlink).
- **`pat configure`** — apre la config nell'editor.

Campi da impostare in `~/.config/pat/config.json`:

| Campo | Valore |
|---|---|
| `mycall` | il tuo nominativo |
| `secure_login_password` | la tua password Winlink (**non** condividerla) |
| `locator` | il tuo grid Maidenhead (es. `JN65CO`) |
| `http_addr` | `localhost:8080` |
| `ax25.engine` | `agwpe`  (→ AGWPE di Direwolf) |
| `agwpe.addr` | `localhost:8000` |

Verifica: `pat env` (deve mostrare il tuo mycall, non "Missing mycall").

## Uso

```bash
pat http                      # web UI: http://localhost:8080 (leggi/componi email)
pat rmslist -m ax25 -b 2m     # elenco RMS in packet 2m (aggiungi -d per riscaricare)
pat connect ax25:///RMCALL    # connetti a un RMS (RMCALL = nominativo del gateway RMS)
pat position                  # invia un position report (richiede il locator)
pat compose                   # componi un messaggio (CLI)
pat read                      # leggi i messaggi in mailbox
```

- `start_packet --pat` avvia già `pat http` (web UI) insieme al resto.
- `pat connect` accetta anche un **alias** definito in `connect_aliases` nel config,
  es. `pat connect telnet` per un test via internet (senza radio).
- La sessione packet gira **sulla frequenza su cui è la radio**: l'RMS deve essere
  in portata. La radio va sintonizzata sul canale packet del RMS.

## Note

- `~/.config/pat/config.json` è **locale** all'utente (fuori dal repo), quindi la
  password Winlink resta privata e non finisce in git.
- `ax25:///CALL` usa l'engine impostato in config (`agwpe`). Alternative esplicite:
  `ax25+agwpe:///CALL`, `ax25+linux:///CALL` (kernel AX.25), `ax25+serial-tnc:///CALL`.
- Per il packet **IP / AMPRNet (44.x)** è un'altra cosa: vedi `configs/ax25_up.sh`
  e `configs/packetnet.conf.example`.
- Pat 1.1.0 usa il path XDG `~/.config/pat/config.json` (non il vecchio `~/.wl2k/`).
