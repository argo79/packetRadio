# Procedura d'emergenza — packetRadio

Checklist rapida per operare in emergenza/grid-down con packetRadio Control.

## 0. Prima di tutto (pre-check, con calma)
- `packetradio detect` — schede audio, CM108/Digirig, RNode, GPS.
- `packetradio check` — validita' della configurazione.
- Verifica batterie/12V e antenna prima di trasmettere.

## 1. Attiva l'interfaccia (GUI/TUI → tab INTERFACCE)
La sequenza e': **RILEVA → attiva IF → avvia il tool → sotto-tool**.
- **IF AUDIO** (Digirig/CM108) → abilita Direwolf e i modi digitali.
- **IF SDR** (dongle) → abilita GQRX/RTL433/DUMP1090.
- **IF RNODE / IF GPS** secondo necessita'.
- I pulsanti grigi sono interfacce assenti o tool non attivabili con la selezione corrente.

## 2. Packet radio / APRS
- **DW TNC 1200** (solo KISS/AGWPE, nessun APRS) oppure **DW APRS** (iGate/beacon).
- **APRS POS** → invia la posizione; **APRS SOS** → beacon d'emergenza (commento SOS EMERGENCY).
- Digipeat/beacon RF si attivano in CONFIG → APRS (richiedono Direwolf attivo).

## 3. Messaggi / Internet via radio
- **Winlink (Pat)**: avvia Pat (web UI http://localhost:8080), invia/ricevi email su packet.
  Per un messaggio di emergenza pronto all'uso: **ICS-213** (GUI/TUI → TOOLS → WINLINK, oppure
  `packetradio winlink ics213 --to <DEST> --msg "..." --send --connect-now --gateway <RMS>`).
- **Reticulum (rnsd + NomadNet)**: messaggistica/file/chat su radio; contatti in TOOLS → CONTATTI.
- **JS8Call / fldigi / QSSTV**: messaggi HF, modi digitali, immagini SSTV (richiedono IF AUDIO).
  Con fldigi aperto e XML-RPC attivo: `packetradio fldigi freq 7074k` / `packetradio fldigi mode PSK31`.
- **Stazioni APRS in ascolto**: MONITOR → **STAZ** (distanza/azimut dal tuo locator) e **STAZ AUTO**.

## 4. Ricezione (SDR)
- **GQRX** (ascolto), **RTL433** (sensori 433/868), **DUMP1090** (ADS-B). Un solo tool SDR alla volta.

## 5. Acqua/energia (consigli)
- Riduci le trasmissioni al minimo, usa i profili ARES; tieni il log dei messaggi.

## Comandi utili
```
packetradio status        # stato componenti
packetradio rnsync        # allinea IP RNode nel config Reticulum
packetradio contacts list # contatti Reticulum
packetradio tui | gui     # interfacce con stati a 3 livelli
packetradio map           # mappa web APRS (tile offline in maps/, funziona senza internet)
packetradio map layers    # elenco mappe offline (cartelle XYZ e *.mbtiles)
```
