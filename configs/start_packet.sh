#!/usr/bin/env bash
###############################################################################
#  start_packet.sh — avvia lo stack packet radio (Direwolf + bridge socat)
###############################################################################
#  Vedi  --help  per l'elenco completo delle opzioni.
###############################################################################
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

CONF="${HOME}/direwolf.conf"
KISS_PORT=8001
AGWPE_PORT=8000
RNS_PTY="/tmp/kiss-direwolf"
DW_LOG="${TMPDIR:-/tmp}/direwolf-${USER}.log"
START_RNS=0
START_PAT=0

# Allinea i file dei tool al file unico (~/.config/packetradio/config.json)
if command -v packetradio >/dev/null 2>&1; then
  packetradio sync >/dev/null 2>&1 || true
elif [[ -f "${SCRIPT_DIR}/../packetradio/__main__.py" ]]; then
  PYTHONPATH="${SCRIPT_DIR}/.." python3 -m packetradio sync >/dev/null 2>&1 || true
fi

# Se manca il gruppo 'audio' (serve per il PTT CM108 su hidraw), rilancia sotto 'sg audio'
if [[ " $(id -nG) " != *" audio "* ]] && command -v sg >/dev/null 2>&1; then
  echo "[*] Gruppo 'audio' non attivo: rilancio con 'sg audio'..."
  _self="$(readlink -f "$0")"
  _cmd="$(printf '%q' "$_self")"
  for _a in "$@"; do _cmd+=" $(printf '%q' "$_a")"; done
  exec sg audio -c "exec bash ${_cmd}"
fi

usage() {
  cat <<EOF
$(basename "$0") — avvia lo stack packet radio (Direwolf + bridge socat)

Uso: $(basename "$0") [OPZIONI]

Avvia:
  - Direwolf (TNC): KISS TCP 8001, AGWPE TCP 8000 (APRS/iGate secondo config)
  - bridge socat: KISS TCP 8001 <-> PTY ${RNS_PTY} (per Reticulum)

Opzioni:
  --packet2400     usa configs/direwolf-packet-2400.conf (packet 2400, niente APRS)
  --conf FILE      usa un file di configurazione Direwolf specifico
  --rns            avvia anche rnsd (~/.local/bin/rnsd)
  --pat            avvia anche pat http (web UI su http://localhost:8080)
  -h, --help       mostra questo aiuto ed esce

Default: config ${HOME}/direwolf.conf  (APRS 1200 + iGate)
Log Direwolf: ${DW_LOG}
Ctrl-C arresta tutto.

Note:
  - PTT CM108: se la shell non e' nel gruppo 'audio', lo script si rilancia con 'sg audio'.
  - La scheda audio viene liberata da PipeWire/PulseAudio solo se occupata.
  - Per il packet IP (dopo lo start):  sudo configs/ax25_up.sh
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --packet2400)
      CONF="${HOME}/.config/packetradio/direwolf-packet-2400.conf"
      [[ -f "$CONF" ]] || CONF="${SCRIPT_DIR}/direwolf-packet-2400.conf" ;;
    --conf)
      shift
      [[ $# -gt 0 ]] || { echo "[!] --conf richiede un file"; exit 2; }
      CONF="$1" ;;
    --rns) START_RNS=1 ;;
    --pat) START_PAT=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opzione sconosciuta: $1"; echo; usage; exit 2 ;;
  esac
  shift
done

command -v direwolf >/dev/null 2>&1 || { echo "[!] direwolf non installato (esegui setup_packet.sh)"; exit 1; }
command -v socat    >/dev/null 2>&1 || { echo "[!] socat non installato (sudo apt install socat)"; exit 1; }
if [ ! -f "$CONF" ]; then
  _tpl="${CONF}.example"
  [ -f "$_tpl" ] || _tpl="${SCRIPT_DIR}/direwolf.conf.example"
  if [ -f "$_tpl" ]; then
    cp "$_tpl" "$CONF"
    echo "[!] Creato $CONF dal template ($_tpl): MODIFICA i tuoi valori (MYCALL, ADEVICE, ...) e rilancia."
  else
    echo "[!] manca $CONF"
  fi
  exit 1
fi

PIDS=()
cleanup() {
  echo
  echo "[*] Arresto in corso..."
  for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null || true; done
}
trap cleanup EXIT INT TERM

port_open() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -ltn 2>/dev/null | grep -qE "[:.]${port}([[:space:]]|$)"
  elif command -v netstat >/dev/null 2>&1; then
    netstat -ltn 2>/dev/null | grep -qE "[:.]${port}([[:space:]]|$)"
  else
    (exec 3<>"/dev/tcp/127.0.0.1/${port}") 2>/dev/null
  fi
}

free_audio_card() {
  local card dev ids id
  card=$(awk 'toupper($1)=="ADEVICE"{for(i=2;i<=NF;i++){if($i ~ /hw:[0-9]+/){t=$i; sub(/.*hw:/,"",t); sub(/[^0-9].*/,"",t); print t; exit}}}' "$CONF" 2>/dev/null || true)
  [ -n "$card" ] || return 0
  dev="/dev/snd/pcmC${card}D0c"
  [ -e "$dev" ] || return 0
  if command -v fuser >/dev/null 2>&1; then
    fuser -s "$dev" 2>/dev/null || return 0
  fi
  if command -v pactl >/dev/null 2>&1; then
    echo "[*] Scheda audio occupata dal sound server: la libero..."
    ids=$(pactl list short cards 2>/dev/null | awk 'tolower($2) ~ /usb/{print $1}' || true)
    for id in $ids; do
      pactl set-card-profile "$id" off >/dev/null 2>&1 || true
    done
    sleep 1
  fi
  if command -v fuser >/dev/null 2>&1 && fuser -s "$dev" 2>/dev/null; then
    echo "[!] Attenzione: $dev e' ancora occupato (altro programma?)."
  fi
  return 0
}

free_audio_card

echo "[*] Avvio Direwolf (config: $CONF) — log: $DW_LOG"
direwolf -c "$CONF" >"$DW_LOG" 2>&1 &
DW_PID=$!
PIDS+=("$DW_PID")

started=0
for ((i=0; i<20; i++)); do
  if ! kill -0 "$DW_PID" 2>/dev/null; then
    echo "[!] Direwolf e' uscito subito. Ultime righe di $DW_LOG:"
    tail -n 25 "$DW_LOG" 2>/dev/null || true
    exit 1
  fi
  if port_open "$KISS_PORT"; then started=1; break; fi
  sleep 0.5
done
if [ "$started" != 1 ]; then
  echo "[!] La porta KISS ${KISS_PORT} non e' in ascolto dopo l'avvio. Log:"
  tail -n 25 "$DW_LOG" 2>/dev/null || true
  exit 1
fi
echo "[ OK ] Direwolf attivo (KISS :${KISS_PORT}, AGWPE :${AGWPE_PORT})."

echo "[*] Avvio bridge socat: KISS TCP(${KISS_PORT}) <-> ${RNS_PTY} ..."
rm -f "$RNS_PTY"
socat "pty,raw,echo=0,link=${RNS_PTY}" "tcp:127.0.0.1:${KISS_PORT}" &
PIDS+=($!)

if [ "$START_RNS" = 1 ]; then
  if [ -x "${HOME}/.local/bin/rnsd" ]; then
    echo "[*] Avvio rnsd (interfaccia 'Digirig Lite via Direwolf' deve essere enabled=yes)..."
    "${HOME}/.local/bin/rnsd" &
    PIDS+=($!)
  elif command -v rnsd >/dev/null 2>&1; then
    echo "[*] Avvio rnsd..."
    rnsd &
    PIDS+=($!)
  else
    echo "[!] rnsd non trovato (pipx install rns)"
  fi
fi

if [ "$START_PAT" = 1 ]; then
  if command -v pat >/dev/null 2>&1; then
    echo "[*] Avvio Pat web UI su http://localhost:8080 ..."
    # GZIP_EXPERIMENT=0: disattiva la compressione gzip sperimentale di Pat 1.1.0
    # (proposta FD -> "Bad checksum" in P2P inviando allegati/messaggi grandi).
    GZIP_EXPERIMENT="${GZIP_EXPERIMENT:-0}" pat http &
    PIDS+=($!)
  else
    echo "[!] pat non installato"
  fi
fi

echo
echo "[OK] Stack attivo:"
echo "     - KISS (Reticulum/QtTermTCP/tncattach) : localhost:${KISS_PORT} (PTY ${RNS_PTY})"
echo "     - AGWPE (Pat/Winlink)                  : localhost:${AGWPE_PORT}"
echo "     - Config Direwolf                      : ${CONF}"
echo "     - Log Direwolf                         : ${DW_LOG}   (tail -f per seguirlo)"
echo "     Ctrl-C per fermare tutto."
echo
wait
