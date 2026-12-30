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
`configs/pat-config.json.example`.

**Modo consigliato — script interattivo** (chiede nominativo, password, locator e la
periferica/trasporto):
```bash
configs/pat-setup.sh
```

**In alternativa a mano:**
- **`pat configure`** — apre la config nell'editor (non resetta l'engine).
- **`pat init`** — setup interattivo con verifica account, ma **riscrive** il config e
  rimette `ax25.engine` a `linux`; dopo `pat init` rimetti `agwpe` (per Direwolf) o
  rilancia `pat-setup.sh`.

### Trasporti / periferiche supportati

| Scelta in `pat-setup.sh` | Trasporto | A cosa serve |
|---|---|---|
| 1 (default) | `ax25 + agwpe` → Direwolf `localhost:8000` | **Direwolf + Digirig + radio** (packet) |
| 2 | `ax25 + serial-tnc` | TNC KISS seriale (Mobilinkd, RNode seriale, Heltec seriale) |
| 3 | `ax25 + linux` | kernel AX.25 (interfaccia tipo `ax0`) |
| 4 | `telnet` | solo internet (test, `pat connect telnet`) |
| 5 | `ardop` | modem HF (richiede `ardopc`) |
| 6 / 7 | `varafm` / `varahf` | VARA (richiede VARA + bridge) |
| 8 | `pactor` | modem SCS PTC |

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
