#!/usr/bin/env bash
###############################################################################
#  ax25_up.sh — porta su il link IP packet radio (kernel AX.25 via kissattach)
###############################################################################
#  Legge i parametri da configs/packetnet.conf e:
#    1) socat PTY  <-> KISS TCP di Direwolf (stessa radio)
#    2) kissattach -> interfaccia AX.25 (es. ax0) col nominativo IU3IOK-12
#    3) assegna NODE_IP (44.61.16.1/28) e route sulla subnet
#
#  Uso:  sudo configs/ax25_up.sh [up|down]
#
#  Prerequisiti:
#    - Direwolf in esecuzione con KISS su 127.0.0.1:8001 e MODEM coerente con
#      BAUD in packetnet.conf:
#        1200 -> ~/direwolf.conf (APRS 1200)
#        2400 -> configs/direwolf-packet-2400.conf
#    - pacchetti: ax25-tools (kissattach), socat
###############################################################################
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SELF="${SCRIPT_DIR}/$(basename "${BASH_SOURCE[0]}")"
CONFIG="${SCRIPT_DIR}/packetnet.conf"

# Serve root (kissattach, ip, axports). Rilancia con sudo se necessario.
if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  exec sudo bash "$SELF" "$@"
fi

[ -f "$CONFIG" ] || { echo "[!] manca $CONFIG"; exit 1; }
# shellcheck disable=SC1090
source "$CONFIG"

PREFIX="${SUBNET#*/}"
PIDFILE="/tmp/kiss-${AXPORT}.socat.pid"
ACTION="${1:-up}"

command -v socat      >/dev/null 2>&1 || { echo "[!] socat mancante (sudo apt install socat)"; exit 1; }
command -v kissattach >/dev/null 2>&1 || { echo "[!] kissattach mancante (sudo apt install ax25-tools)"; exit 1; }

port_open() {
  (exec 3<>"/dev/tcp/${KISS_HOST}/${KISS_PORT}") 2>/dev/null
}

# --- rileva il MODEM (baud) della Direwolf in ascolto sulla KISS ---
detect_baud() {
  local pid="" cmdline conf baud
  pid=$(ss -ltnp 2>/dev/null | grep -E "[:.]${KISS_PORT}[[:space:]]" | grep -oE 'pid=[0-9]+' | head -n1 | cut -d= -f2 || true)
  if [ -z "${pid:-}" ] && command -v fuser >/dev/null 2>&1; then
    pid=$(fuser "${KISS_PORT}/tcp" 2>/dev/null | grep -oE '[0-9]+' | head -n1 || true)
  fi
  if [ -z "${pid:-}" ] && command -v pgrep >/dev/null 2>&1; then
    pid=$(pgrep -x direwolf 2>/dev/null | head -n1 || true)
  fi
  [ -n "${pid:-}" ] || return 1
  cmdline=$(tr '\000' ' ' < "/proc/${pid}/cmdline" 2>/dev/null || true)
  conf=$(printf '%s' "$cmdline" | sed -n 's/.*[[:space:]]-c[[:space:]]\([^[:space:]]*\).*/\1/p')
  [ -n "${conf:-}" ] && [ -f "$conf" ] || return 2
  baud=$(grep -iE '^[[:space:]]*MODEM[[:space:]]+' "$conf" | head -n1 | awk '{print $2}')
  case "${baud:-}" in ''|*[!0-9]*) return 3 ;; esac
  printf '%s' "$baud"
}

ax25_down() {
  echo "[*] Smonto ${AXPORT}..."
  ip link set "$AXPORT" down 2>/dev/null || true
  pkill -f "kissattach .*${AXPORT}" 2>/dev/null || true
  pkill -f "socat .*${SOCAT_PTY}"   2>/dev/null || true
  if [ -f "$PIDFILE" ]; then kill "$(cat "$PIDFILE")" 2>/dev/null || true; rm -f "$PIDFILE"; fi
  rm -f "$SOCAT_PTY"
  echo "[OK] ${AXPORT} smontato."
}

ax25_up() {
  if ! port_open; then
    echo "[!] Direwolf KISS non in ascolto su ${KISS_HOST}:${KISS_PORT}."
    echo "    Avvia prima:  start_packet   (1200/APRS)   oppure"
    echo "                  direwolf -c ${SCRIPT_DIR}/direwolf-packet-2400.conf   (2400)"
    exit 1
  fi

  # --- BAUD: "auto" = dal MODEM della Direwolf; oppure forzato in packetnet.conf ---
  if [ "${BAUD:-auto}" = "auto" ]; then
    det="$(detect_baud || true)"
    if [ -z "${det:-}" ]; then
      echo "[!] Non riesco a leggere il MODEM della Direwolf in esecuzione."
      echo "    Avvia Direwolf oppure forza BAUD=1200/2400 in packetnet.conf."
      exit 1
    fi
    BAUD="$det"
    echo "[*] MODEM rilevato da Direwolf: ${BAUD} baud"
  else
    det="$(detect_baud || true)"
    if [ -n "${det:-}" ] && [ "$det" != "$BAUD" ]; then
      echo "[!] Attenzione: packetnet.conf BAUD=${BAUD} ma Direwolf e' a MODEM ${det}."
    fi
  fi

  # chiude eventuale sessione precedente
  ip link show "$AXPORT" >/dev/null 2>&1 && ax25_down

  # moduli kernel AX.25 (best effort)
  modprobe ax25  2>/dev/null || true
  modprobe mkiss 2>/dev/null || true

  # voce /etc/ax25/axports (nome interfaccia, nominativo, baud, paclen, window)
  mkdir -p /etc/ax25
  [ -f /etc/ax25/axports ] || : > /etc/ax25/axports
  sed -i "/^${AXPORT}[[:space:]]/d" /etc/ax25/axports
  echo "${AXPORT} ${CALLSIGN}-${SSID} ${BAUD} ${PACLEN} ${WINDOW} RRP-ITALY ${FREQ_MHZ}MHz packet" >> /etc/ax25/axports
  echo "[*] axports: $(grep "^${AXPORT}[[:space:]]" /etc/ax25/axports)"

  # socat PTY <-> KISS TCP (staccato dal terminale)
  rm -f "$SOCAT_PTY"
  setsid socat "pty,raw,echo=0,link=${SOCAT_PTY}" "tcp:${KISS_HOST}:${KISS_PORT}" </dev/null >/dev/null 2>&1 &
  echo $! > "$PIDFILE"
  for _ in $(seq 1 25); do [ -e "$SOCAT_PTY" ] && break; sleep 0.2; done
  [ -e "$SOCAT_PTY" ] || { echo "[!] PTY ${SOCAT_PTY} non creata"; exit 1; }

  # kissattach -> interfaccia AX.25
  kissattach "$SOCAT_PTY" "$AXPORT"
  # mkiss (CRC auto) usa il campo 'channel' del KISS in modo non standard -> Direwolf
  # lo rifiuta ("Invalid transmit channel"). Imposto CRC none sul porto AX.25.
  command -v kissparms >/dev/null 2>&1 && kissparms -c 1 -p "$AXPORT" 2>/dev/null || true
  sleep 0.5

  # IP + interfaccia up
  ip link set "$AXPORT" up
  ip addr flush dev "$AXPORT" 2>/dev/null || true
  ip addr add "${NODE_IP}/${PREFIX}" dev "$AXPORT"

  echo
  echo "[OK] Link packet attivo (kernel AX.25):"
  ip -br addr show "$AXPORT"
  echo "     IP ${NODE_IP}/${PREFIX}   nominativo ${CALLSIGN}-${SSID}   MODEM atteso ${BAUD} baud @ ${FREQ_MHZ} MHz"
  echo "     Test:  ping -I ${AXPORT} ${NODE_IP%.*}.2"
}

case "$ACTION" in
  up)        ax25_up ;;
  down)      ax25_down ;;
  -h|--help) grep '^#' "$0" | tail -n +2 | sed 's/^# \{0,1\}//' ;;
  *) echo "Uso: $0 [up|down]"; exit 2 ;;
esac
