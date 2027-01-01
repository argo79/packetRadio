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
pat compose                   # componi un messaggio (CLI, interattivo)
pat read                      # leggi i messaggi in mailbox
```

> `pat compose` è **non interattivo** se gli passi almeno un'opzione: il corpo si legge
> da stdin (es. `echo "ciao" | pat compose -s "oggetto" IU3XYZ`), e il messaggio finisce
> nella outbox (`~/.local/share/pat/mailbox/<CALL>/out/*.b2f`). È quello che usa
> `packetradio winlink` (vedi sotto).

- `start_packet --pat` avvia già `pat http` (web UI) insieme al resto.
- `pat connect` accetta anche un **alias** definito in `connect_aliases` nel config,
  es. `pat connect telnet` per un test via internet (senza radio).
- La sessione packet gira **sulla frequenza su cui è la radio**: l'RMS deve essere
  in portata. La radio va sintonizzata sul canale packet del RMS.

## ICS-213 e invio rapido (packetRadio Control)

Dalla dashboard (GUI/TUI) o da CLI si compone il form **ICS-213 General Message**, lo si
posta nella **outbox** di Pat e — se vuoi — ci si connette al gateway RMS in un colpo solo:

```bash
# 1) crea il form e lo mostra a video (nessuna trasmissione)
packetradio winlink ics213 --to IU3XYZ --subject "ICS-213" --msg "Testo del messaggio"

# 2) form + outbox Pat (pat compose)
packetradio winlink ics213 --to IU3XYZ -s "ICS-213" --msg "Testo del messaggio" --send

# 3) form + outbox + trasmissione al gateway (pat connect)
packetradio winlink ics213 --to IU3XYZ -s "ICS-213" --msg "..." --send --connect-now --gateway RMCALL

# solo connessione: invia l'outbox e scarica la posta in arrivo
packetradio winlink connect --gateway RMCALL          # oppure --alias telnet / --url ax25:///RMCALL
packetradio winlink rms --band 2m                     # elenco RMS in packet 2m (pat rmslist)
packetradio winlink outbox                            # elenco dei form generati
```

- I form sono salvati in `~/.local/state/packetradio/winlink/ICS213-<data>.txt` (mai sovrascritti).
- `--attach` allega anche il file `.txt` del form; senza, il testo del form va nel **corpo**
  del messaggio (meno aria su 1200 baud).
- Comandi usati sotto il cofano: `pat compose -s <oggetto> [-a <file>] <destinatario>` con
  corpo da **stdin**; poi `pat connect ax25:///RMCALL` (o l'alias configurato).
- **GUI**: TOOLS → WINLINK → **ICS-213** (form con OUTBOX / OUTBOX + CONNECT) e **PAT CONNECT**.
  **TUI**: TOOLS → WINLINK → **ICS-213** (destinatario, oggetto, testo) e **PAT CONNECT**.
- **Config**: `winlink.gateway` (nominativo RMS o URL), `winlink.alias` (es. `telnet`),
  `winlink.connect_timeout` (default 240 s).
- Nota: `pat connect` resta in ascolto finché la sessione non finisce; in GUI/TUI gira in
  background, da CLI interrompi con Ctrl-C.

## P2P (Pat ↔ Pat, senza internet)

Collegamento diretto tra due Pat (es. i tuoi due PC con radio + Digirig), senza RMS/CMS.
Uno fa da **listener** (aspetta), l'altro da **client**.

**Prerequisiti (entrambi i lati):**
- Stessa frequenza e stesso **MODEM** (es. 2400 QPSK) sulle due radio.
- `ax25.engine = "agwpe"` e `agwpe.addr = "localhost:8000"` (AGWPE di Direwolf attivo).
- `"listen": ["ax25"]` nella config di **ogni** lato che deve poter ricevere connessioni
  in ingresso (il template e `pat-setup.sh` ora lo impostano di default).

**Lato listener** (es. `mycall` = `IU3IOK-5`):
```bash
pat listen      # solo listener: stampa "Listening for incoming traffic on ax25..."
# oppure
pat http        # web UI + listener (se listen: ["ax25"] è in config)
```
Deve comparire `Listening for incoming traffic on ax25...` + `AGWPE TNC (...) initialized`.

**Lato client** (es. `IU3IOK`):
```bash
pat connect ax25:///IU3IOK-5     # oppure un alias: pat connect p2p
```

**Regole importanti**
- Il nominativo del listener deve essere **esattamente** quello usato nella URL
  (SSID compreso): `ax25:///IU3IOK-5`.
- I due lati devono avere nominativi **distinti** (SSID diversi: `IU3IOK` vs
  `IU3IOK-5`); niente stesso nominativo su due stazioni.
- Il client si connette al nominativo **su cui il listener ascolta** (il suo `mycall`),
  non ad altri SSID.
- Alias: in `~/.config/pat/config.json` → `"connect_aliases"` aggiungi
  `"p2p": "ax25+agwpe:///IU3IOK-5"`.

**Troubleshooting**

| Sintomo | Causa probabile | Rimedio |
|---|---|---|
| `Unable to establish connection ... DISCONNECTED RETRYOUT` | nessun nodo in aria a quel nominativo, o frequenza/MODEM diversi | controlla nominativo, frequenza e MODEM (1200 vs 2400) su entrambe le radio |
| `Connected to XXX (AX.25)` e **subito** `Exchange failed: connection lost` | il peer accetta a livello AX.25 ma **non ha Pat in ascolto** (o `ax25.engine` sbagliato, es. `linux` dopo `pat init`) | sul peer: `pat listen` (o `pat http` con `listen:["ax25"]`) e `engine:"agwpe"`; verifica che stampi `Listening for incoming traffic on ax25...` |
| il peer chiama `TUOCALL-1`/`-2` ma nessuno risponde | il listener ascolta su un altro SSID (il suo `mycall`) | chiama il nominativo registrato dal listener (es. `TUOCALL` o quello configurato) |
| Pat mostra **"Ready"** invece di `Listening for incoming traffic on ax25...` | `"listen"` non contiene `"ax25"` (es. `[]` dal vecchio template) → non accetta connessioni | metti `"listen": ["ax25"]` (o `configs/pat-setup.sh` rispondendo Sì) e ricarica/riavvia Pat |
| `*** Bad checksum` / `Exchange failed: Bad checksum` (spesso inviando allegati) | compressione **gzip sperimentale** di Pat 1.1.0 (proposta `FD`, `GZIP_EXPERIMENT`) | ferma Pat e riavvialo con `GZIP_EXPERIMENT=0 pat http` (oppure `export GZIP_EXPERIMENT=0` **prima**: una variabile non esportata non basta); verifica `GZIP_EXPERIMENT=0 pat env \| grep GZIP` → `"0"`. `start_packet --pat` lo fa già di default |

> Nota: in `~/.local/state/pat/pat.log` deve comparire
> `Listening for incoming traffic on ax25...` (e `AGWPE TNC (...) initialized`).
> Se dice `Listening for incoming traffic on ax25+linux...` l'engine è il **kernel
> AX.25** (porta `wl2k`), non l'AGWPE di Direwolf: rimetti `"engine": "agwpe"`
> (`configs/pat-setup.sh` → scelta 1) e riavvia Pat.
> Diagnosi automatica su ciascun PC: `configs/pat-check.sh`.

## Note

- `~/.config/pat/config.json` è **locale** all'utente (fuori dal repo), quindi la
  password Winlink resta privata e non finisce in git.
- `ax25:///CALL` usa l'engine impostato in config (`agwpe`). Alternative esplicite:
  `ax25+agwpe:///CALL`, `ax25+linux:///CALL` (kernel AX.25), `ax25+serial-tnc:///CALL`.
- Per il packet **IP / AMPRNet (44.x)** è un'altra cosa: vedi `configs/ax25_up.sh`
  e `configs/packetnet.conf.example`.
- Pat 1.1.0 usa il path XDG `~/.config/pat/config.json` (non il vecchio `~/.wl2k/`).
