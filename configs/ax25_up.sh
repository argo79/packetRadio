#!/usr/bin/env bash
###############################################################################
#  ax25_up.sh — porta su il link IP packet radio (kernel AX.25 via kissattach)
###############################################################################
#  Legge configs/packetnet.conf (copia da packetnet.conf.example se manca) e:
#    1) sorgente KISS:  tcp (Direwolf)  oppure  serial (TNC KISS seriale)
#    2) kissattach -> interfaccia AX.25 (ax0) col nominativo CALLSIGN-SSID
#    3) kissparms  -> CRC none + tempi TX (TXDELAY/TXTAIL/PERSIST/SLOTTIME)
#    4) filtro rumore (multicast/broadcast/IPv6 in uscita su ax0) - default ON
#    5) tuning ARP/neigh per link lento
#    6) assegna NODE_IP/PREFIX + ARP statica opzionale (PEER_CALLSIGN)
#
#  Uso:  sudo configs/ax25_up.sh [up|down]
###############################################################################
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SELF="${SCRIPT_DIR}/$(basename "${BASH_SOURCE[0]}")"

# home dell'utente operatore (anche dopo 'sudo')
U_HOME="${HOME}"
if [[ -n "${SUDO_USER:-}" ]]; then
  U_HOME="$(getent passwd "${SUDO_USER}" | cut -d: -f6)"
fi
CONFIG="${U_HOME}/.config/packetradio/packetnet.conf"
LEGACY_CONFIG="${SCRIPT_DIR}/packetnet.conf"
EXAMPLE="${SCRIPT_DIR}/packetnet.conf.example"
if [[ ! -f "$CONFIG" && -f "$LEGACY_CONFIG" ]]; then
  CONFIG="$LEGACY_CONFIG"
fi

# Allinea packetnet.conf al file unico (~/.config/packetradio/config.json), come utente
if [[ ${EUID:-$(id -u)} -ne 0 && -f "${U_HOME}/.config/packetradio/config.json" ]]; then
  if [[ -f "${SCRIPT_DIR}/../packetradio/__main__.py" ]] && command -v python3 >/dev/null 2>&1; then
    HOME="${U_HOME}" PYTHONPATH="${SCRIPT_DIR}/.." python3 -m packetradio sync >/dev/null 2>&1 || true
  elif command -v packetradio >/dev/null 2>&1; then
    HOME="${U_HOME}" packetradio sync >/dev/null 2>&1 || true
  fi
fi

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  exec sudo bash "$SELF" "$@"
fi

if [[ ! -f "$CONFIG" ]]; then
  echo "[!] Manca $CONFIG"
  if [[ -f "$EXAMPLE" ]]; then
    cp "$EXAMPLE" "$CONFIG"
    echo "    Creato $CONFIG dal template: MODIFICA i TUOI valori (CALLSIGN, NODE_IP, SUBNET, ...) e riprova."
  else
    echo "    Template $EXAMPLE non trovato."
  fi
  exit 1
fi
# shellcheck disable=SC1090
source "$CONFIG"

: "${BAUD:=auto}"; : "${AXPORT:=ax0}"; : "${PACLEN:=256}"; : "${WINDOW:=4}"
: "${KISS_MODE:=tcp}"; : "${KISS_HOST:=127.0.0.1}"; : "${KISS_PORT:=8001}"; : "${SOCAT_PTY:=/tmp/kiss-ax25}"
: "${KISS_SERIAL:=/dev/ttyACM0}"; : "${KISS_BAUD:=115200}"
: "${TXDELAY:=300}"; : "${TXTAIL:=30}"; : "${PERSIST:=128}"; : "${SLOTTIME:=100}"
: "${FILTER_MULTICAST:=1}"; : "${PEER_IP:=}"; : "${PEER_CALLSIGN:=}"
: "${ARP_RETRANS_MS:=5000}"; : "${ARP_MCAST_SOLICIT:=5}"; : "${ARP_UCAST_SOLICIT:=5}"
: "${ARP_REACHABLE_MS:=300000}"; : "${ARP_GC_STALE:=300}"

PREFIX="${SUBNET#*/}"
PIDFILE="/tmp/kiss-${AXPORT}.socat.pid"
NFT_TABLE="ax25filter"
ACTION="${1:-up}"

command -v kissattach >/dev/null 2>&1 || { echo "[!] kissattach mancante (sudo apt install ax25-tools)"; exit 1; }
if [ "$KISS_MODE" = "tcp" ]; then
  command -v socat >/dev/null 2>&1 || { echo "[!] socat mancante (sudo apt install socat)"; exit 1; }
fi

port_open() { (exec 3<>"/dev/tcp/${KISS_HOST}/${KISS_PORT}") 2>/dev/null; }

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

filter_on() {
  sysctl -w "net.ipv6.conf.${AXPORT}.disable_ipv6=1" >/dev/null 2>&1 || true
  if command -v nft >/dev/null 2>&1; then
    nft list table inet "$NFT_TABLE" >/dev/null 2>&1 || nft add table inet "$NFT_TABLE"
    nft "add chain inet $NFT_TABLE output { type filter hook output priority 0; }" 2>/dev/null || true
    nft flush chain inet "$NFT_TABLE" output 2>/dev/null || true
    nft add rule inet "$NFT_TABLE" output oifname "$AXPORT" ip daddr 224.0.0.0/4 drop
    nft add rule inet "$NFT_TABLE" output oifname "$AXPORT" ip daddr 255.255.255.255/32 drop
    echo "[*] Filtro multicast/broadcast/IPv6 attivo su ${AXPORT} (nft)."
  elif command -v iptables >/dev/null 2>&1; then
    iptables -C OUTPUT -o "$AXPORT" -d 224.0.0.0/4 -j DROP 2>/dev/null || iptables -I OUTPUT -o "$AXPORT" -d 224.0.0.0/4 -j DROP
    iptables -C OUTPUT -o "$AXPORT" -d 255.255.255.255/32 -j DROP 2>/dev/null || iptables -I OUTPUT -o "$AXPORT" -d 255.255.255.255/32 -j DROP
    echo "[*] Filtro multicast/broadcast/IPv6 attivo su ${AXPORT} (iptables)."
  else
    echo "[!] Ne' nft ne' iptables: filtro non applicato."
  fi
}
filter_off() {
  if command -v nft >/dev/null 2>&1; then nft delete table inet "$NFT_TABLE" 2>/dev/null || true; fi
  if command -v iptables >/dev/null 2>&1; then
    iptables -D OUTPUT -o "$AXPORT" -d 224.0.0.0/4 -j DROP 2>/dev/null || true
    iptables -D OUTPUT -o "$AXPORT" -d 255.255.255.255/32 -j DROP 2>/dev/null || true
  fi
}

tune_neigh() {
  sysctl -w "net.ipv4.neigh.${AXPORT}.retrans_time_ms=${ARP_RETRANS_MS}" >/dev/null 2>&1 || true
  sysctl -w "net.ipv4.neigh.${AXPORT}.mcast_solicit=${ARP_MCAST_SOLICIT}" >/dev/null 2>&1 || true
  sysctl -w "net.ipv4.neigh.${AXPORT}.ucast_solicit=${ARP_UCAST_SOLICIT}" >/dev/null 2>&1 || true
  sysctl -w "net.ipv4.neigh.${AXPORT}.base_reachable_time_ms=${ARP_REACHABLE_MS}" >/dev/null 2>&1 || true
  sysctl -w "net.ipv4.neigh.${AXPORT}.gc_stale_time=${ARP_GC_STALE}" >/dev/null 2>&1 || true
}

ax25_down() {
  echo "[*] Smonto ${AXPORT}..."
  filter_off
  ip link set "$AXPORT" down 2>/dev/null || true
  pkill -f "kissattach .*${AXPORT}" 2>/dev/null || true
  pkill -f "socat .*${SOCAT_PTY}"   2>/dev/null || true
  if [ -f "$PIDFILE" ]; then kill "$(cat "$PIDFILE")" 2>/dev/null || true; rm -f "$PIDFILE"; fi
  rm -f "$SOCAT_PTY"
  echo "[OK] ${AXPORT} smontato."
}

ax25_up() {
  if [ "$KISS_MODE" = "serial" ]; then
    [ -e "$KISS_SERIAL" ] || { echo "[!] TNC seriale $KISS_SERIAL non trovato"; exit 1; }
    if [ "$BAUD" = "auto" ]; then
      echo "[!] KISS_MODE=serial: BAUD=auto non rilevabile (niente Direwolf). Uso 1200."
      BAUD="1200"
    fi
  else
    if ! port_open; then
      echo "[!] Direwolf KISS non in ascolto su ${KISS_HOST}:${KISS_PORT}."
      echo "    Avvia prima:  start_packet  (1200/APRS)  oppure  start_packet --packet2400"
      exit 1
    fi
    if [ "${BAUD}" = "auto" ]; then
      det="$(detect_baud || true)"
      if [ -z "${det:-}" ]; then
        echo "[!] Non riesco a leggere il MODEM della Direwolf. Avviala o forza BAUD=1200/2400."
        exit 1
      fi
      BAUD="$det"; echo "[*] MODEM rilevato da Direwolf: ${BAUD} baud"
    else
      det="$(detect_baud || true)"
      if [ -n "${det:-}" ] && [ "$det" != "$BAUD" ]; then
        echo "[!] Attenzione: BAUD=${BAUD} in packetnet.conf ma Direwolf e' a MODEM ${det}."
      fi
    fi
  fi

  ip link show "$AXPORT" >/dev/null 2>&1 && ax25_down

  modprobe ax25  2>/dev/null || true
  modprobe mkiss 2>/dev/null || true

  mkdir -p /etc/ax25
  [ -f /etc/ax25/axports ] || : > /etc/ax25/axports
  sed -i "/^${AXPORT}[[:space:]]/d" /etc/ax25/axports
  echo "${AXPORT} ${CALLSIGN}-${SSID} ${BAUD} ${PACLEN} ${WINDOW} ${FREQ_MHZ}MHz packet" >> /etc/ax25/axports
  echo "[*] axports: $(grep "^${AXPORT}[[:space:]]" /etc/ax25/axports)"

  if [ "$KISS_MODE" = "serial" ]; then
    echo "[*] TNC seriale: ${KISS_SERIAL} @ ${KISS_BAUD} baud -> kissattach ${AXPORT}"
    command -v stty >/dev/null 2>&1 && stty -F "$KISS_SERIAL" "$KISS_BAUD" raw -echo 2>/dev/null || true
    kissattach "$KISS_SERIAL" "$AXPORT"
  else
    rm -f "$SOCAT_PTY"
    setsid socat "pty,raw,echo=0,link=${SOCAT_PTY}" "tcp:${KISS_HOST}:${KISS_PORT}" </dev/null >/dev/null 2>&1 &
    echo $! > "$PIDFILE"
    for _ in $(seq 1 25); do [ -e "$SOCAT_PTY" ] && break; sleep 0.2; done
    [ -e "$SOCAT_PTY" ] || { echo "[!] PTY ${SOCAT_PTY} non creata"; exit 1; }
    kissattach "$SOCAT_PTY" "$AXPORT"
  fi

  [ "${FILTER_MULTICAST}" = "1" ] && filter_on

  ip link set "$AXPORT" up
  ip addr flush dev "$AXPORT" 2>/dev/null || true
  ip addr add "${NODE_IP}/${PREFIX}" dev "$AXPORT"

  tune_neigh

  if command -v kissparms >/dev/null 2>&1; then
    kissparms -c 1 -t "$TXDELAY" -l "$TXTAIL" -r "$PERSIST" -s "$SLOTTIME" -f n -p "$AXPORT" 2>/dev/null || true
  fi
  sleep 0.5

  if [ -n "${PEER_IP}" ] && [ -n "${PEER_CALLSIGN}" ]; then
    if arp -H ax25 -s "$PEER_IP" "$PEER_CALLSIGN" dev "$AXPORT" 2>/dev/null; then
      echo "[*] ARP statica: ${PEER_IP} -> ${PEER_CALLSIGN}"
    else
      echo "[!] ARP statica non impostata (${PEER_IP}/${PEER_CALLSIGN})."
    fi
  fi

  echo
  echo "[OK] Link packet attivo (kernel AX.25):"
  ip -br addr show "$AXPORT"
  echo "     IP ${NODE_IP}/${PREFIX}   nominativo ${CALLSIGN}-${SSID}   MODEM ${BAUD} baud @ ${FREQ_MHZ} MHz"
  echo "     KISS=${KISS_MODE}  TX: txdelay=${TXDELAY}ms txtail=${TXTAIL}ms persist=${PERSIST} slottime=${SLOTTIME}ms  filtro=${FILTER_MULTICAST}"
  [ -n "${PEER_IP}" ] && echo "     Test:  ping -I ${AXPORT} ${PEER_IP}"
}

case "$ACTION" in
  up)        ax25_up ;;
  down)      ax25_down ;;
  -h|--help) grep '^#' "$0" | tail -n +2 | sed 's/^# \{0,1\}//' ;;
  *) echo "Uso: $0 [up|down]"; exit 2 ;;
esac
