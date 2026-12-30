#!/usr/bin/env bash
###############################################################################
#  pat-setup.sh — setup INTERATTIVO di Pat (Winlink)
###############################################################################
#  Crea/aggiorna ~/.config/pat/config.json chiedendo i dati e la periferica.
#  Uso:  configs/pat-setup.sh
###############################################################################
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="${SCRIPT_DIR}/pat-config.json.example"
TARGET="${HOME}/.config/pat/config.json"

command -v python3 >/dev/null 2>&1 || { echo "[!] serve python3"; exit 1; }
[ -f "$TEMPLATE" ] || { echo "[!] manca $TEMPLATE"; exit 1; }

cur_mycall=""; cur_locator=""; cur_http="localhost:8080"
if [ -f "$TARGET" ]; then
  cur_mycall=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('mycall',''))" "$TARGET" 2>/dev/null || true)
  cur_locator=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('locator',''))" "$TARGET" 2>/dev/null || true)
  cur_http=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('http_addr','localhost:8080'))" "$TARGET" 2>/dev/null || true)
fi

ask() { local p="$1" d="${2:-}"; if [ -n "$d" ]; then read -r -p "$p [$d]: " REPLY; REPLY="${REPLY:-$d}"; else read -r -p "$p: " REPLY; fi; }

echo "== Pat — setup interattivo (Winlink) =="
ask "Nominativo (mycall)" "$cur_mycall"; mycall="$REPLY"
[ -n "$mycall" ] && [ "$mycall" != "N0CALL" ] || { echo "[!] nominativo obbligatorio"; exit 1; }
ask "Locator Maidenhead (es. JN65CO)" "$cur_locator"; locator="$REPLY"
read -r -s -p "Password Winlink (invio = lascia l'attuale): " pw; echo
ask "Web UI addr" "$cur_http"; http_addr="$REPLY"

echo
echo "Periferica / trasporto:"
echo "  1) ax25 + AGWPE      -> Direwolf (Digirig + radio)              [consigliato]"
echo "  2) ax25 + serial-tnc -> TNC seriale KISS (Mobilinkd, RNode, Heltec)"
echo "  3) ax25 + linux      -> kernel AX.25 (interfaccia tipo ax0)"
echo "  4) telnet            -> solo internet (test)"
echo "  5) ardop             -> modem HF (ardopc)"
echo "  6) varafm            -> VARA FM"
echo "  7) varahf            -> VARA HF"
echo "  8) pactor            -> modem SCS PTC"
ask "Scelta" "1"; choice="$REPLY"

PAT_ENGINE=""; PAT_AGWPE_ADDR=""; PAT_SERIAL_PATH=""; PAT_SERIAL_BAUD=""; PAT_HBAUD=""
PAT_AX25_LINUX_PORT=""; PAT_ARDOP_ADDR=""; PAT_VARAFM_ADDR=""; PAT_VARAHF_ADDR=""
PAT_PACTOR_PATH=""; PAT_PACTOR_BAUD=""

case "$choice" in
  1) PAT_ENGINE="agwpe"; ask "AGWPE addr (Direwolf)" "localhost:8000"; PAT_AGWPE_ADDR="$REPLY" ;;
  2) PAT_ENGINE="serial-tnc"; ask "Porta seriale TNC" "/dev/ttyACM0"; PAT_SERIAL_PATH="$REPLY"; ask "Baud seriale TNC" "115200"; PAT_SERIAL_BAUD="$REPLY"; ask "Baud RF (hbaud)" "1200"; PAT_HBAUD="$REPLY" ;;
  3) PAT_ENGINE="linux"; ask "Porta axports (kernel AX.25)" "wl2k"; PAT_AX25_LINUX_PORT="$REPLY" ;;
  4) echo "telnet: usa 'pat connect telnet' (nessun engine da cambiare)." ;;
  5) ask "ARDOP addr" "localhost:8515"; PAT_ARDOP_ADDR="$REPLY" ;;
  6) ask "VARA FM addr" "localhost:8300"; PAT_VARAFM_ADDR="$REPLY" ;;
  7) ask "VARA HF addr" "localhost:8300"; PAT_VARAHF_ADDR="$REPLY" ;;
  8) ask "Porta modem SCS PTC" "/dev/ttyUSB0"; PAT_PACTOR_PATH="$REPLY"; ask "Baud modem" "57600"; PAT_PACTOR_BAUD="$REPLY" ;;
  *) echo "[!] scelta non valida"; exit 2 ;;
esac

ask "Accettare connessioni Winlink P2P in ingresso (listen ax25)? (S/n)" "S"; listen_ans="$REPLY"
case "$listen_ans" in [nN]*) PAT_LISTEN="0" ;; *) PAT_LISTEN="1" ;; esac

export PAT_MYCALL="$mycall" PAT_LOCATOR="$locator" PAT_PW="${pw:-}" PAT_HTTP="$http_addr"
export PAT_ENGINE PAT_AGWPE_ADDR PAT_SERIAL_PATH PAT_SERIAL_BAUD PAT_HBAUD
export PAT_AX25_LINUX_PORT PAT_ARDOP_ADDR PAT_VARAFM_ADDR PAT_VARAHF_ADDR PAT_PACTOR_PATH PAT_PACTOR_BAUD PAT_LISTEN

python3 - "$TEMPLATE" "$TARGET" <<'PY'
import json, os, sys
tpl, dst = sys.argv[1], sys.argv[2]
tplcfg = json.load(open(tpl))
if os.path.exists(dst):
    cfg = json.load(open(dst))
    for k, v in tplcfg.items():
        cfg.setdefault(k, v)
else:
    cfg = tplcfg
env = os.environ.get
cfg["mycall"] = env("PAT_MYCALL", cfg.get("mycall", ""))
cfg["locator"] = env("PAT_LOCATOR", cfg.get("locator", ""))
if env("PAT_PW"): cfg["secure_login_password"] = env("PAT_PW")
cfg["http_addr"] = env("PAT_HTTP", cfg.get("http_addr", "localhost:8080"))
if env("PAT_ENGINE"): cfg.setdefault("ax25", {})["engine"] = env("PAT_ENGINE")
if env("PAT_LISTEN") == "1": cfg["listen"] = ["ax25"]
elif env("PAT_LISTEN") == "0": cfg["listen"] = []
if env("PAT_AGWPE_ADDR"): cfg.setdefault("agwpe", {})["addr"] = env("PAT_AGWPE_ADDR")
if env("PAT_SERIAL_PATH"): cfg.setdefault("serial-tnc", {})["path"] = env("PAT_SERIAL_PATH")
if env("PAT_SERIAL_BAUD"): cfg.setdefault("serial-tnc", {})["serial_baud"] = int(env("PAT_SERIAL_BAUD"))
if env("PAT_HBAUD"): cfg.setdefault("serial-tnc", {})["hbaud"] = int(env("PAT_HBAUD"))
if env("PAT_AX25_LINUX_PORT"): cfg.setdefault("ax25_linux", {})["port"] = env("PAT_AX25_LINUX_PORT")
if env("PAT_ARDOP_ADDR"): cfg.setdefault("ardop", {})["addr"] = env("PAT_ARDOP_ADDR")
if env("PAT_VARAFM_ADDR"): cfg.setdefault("varafm", {})["addr"] = env("PAT_VARAFM_ADDR")
if env("PAT_VARAHF_ADDR"): cfg.setdefault("varahf", {})["addr"] = env("PAT_VARAHF_ADDR")
if env("PAT_PACTOR_PATH"): cfg.setdefault("pactor", {})["path"] = env("PAT_PACTOR_PATH")
if env("PAT_PACTOR_BAUD"): cfg.setdefault("pactor", {})["baudrate"] = int(env("PAT_PACTOR_BAUD"))
os.makedirs(os.path.dirname(dst), exist_ok=True)
json.dump(cfg, open(dst, "w"), indent=2)
print("config scritta:", dst)
PY

echo
echo "== Verifica =="
command -v pat >/dev/null 2>&1 && (pat env 2>&1 | head -8 || true)
echo
echo "Fatto. Prossimi passi:"
echo "  - start_packet           (Direwolf attivo: AGWPE 8000 / KISS 8001)"
echo "  - pat http               (web UI: http://${http_addr})"
echo "  - pat rmslist -m ax25 -b 2m   /   pat connect ax25:///RMCALL"
