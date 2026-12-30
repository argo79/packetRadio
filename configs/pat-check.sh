#!/usr/bin/env bash
###############################################################################
#  pat-check.sh — diagnosi rapida Pat + Direwolf (Winlink / packet P2P)
###############################################################################
#  Mostra: config (mycall, listen, engine, agwpe.addr), processi attivi,
#  porta AGWPE 8000, se il listener di Pat e' partito, ultimi eventi del log.
#  Uso:  configs/pat-check.sh
###############################################################################
set -uo pipefail

CFG="${HOME}/.config/pat/config.json"
LOG="${HOME}/.local/state/pat/pat.log"

echo "== Config Pat =="
if [ -f "$CFG" ]; then
  python3 - "$CFG" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
ax = c.get("ax25") or {}
print("  mycall          :", c.get("mycall"))
print("  listen          :", c.get("listen"))
print("  ax25.engine     :", ax.get("engine"))
print("  agwpe.addr      :", (c.get("agwpe") or {}).get("addr"))
print("  ax25_linux.port :", (c.get("ax25_linux") or {}).get("port"))
if ax.get("engine") != "agwpe":
    print("  [!] engine != agwpe -> il listener NON usa l'AGWPE di Direwolf")
    print("      metti \"engine\": \"agwpe\" (configs/pat-setup.sh -> scelta 1)")
PY
else
  echo "  [!] manca $CFG"
fi

echo
echo "== Processi =="
pgrep -ax pat      || echo "  [!] pat NON attivo"
pgrep -ax direwolf || echo "  [!] direwolf NON attivo"

echo
echo "== Porta AGWPE 8000 (Direwolf) =="
if (exec 3<>/dev/tcp/127.0.0.1/8000) 2>/dev/null; then
  echo "  OK: 127.0.0.1:8000 in ascolto"
else
  echo "  [!] 127.0.0.1:8000 non raggiungibile (Direwolf AGWPORT 8000?)"
fi

echo
echo "== Listener Pat (log) =="
if [ -f "$LOG" ]; then
  line="$(grep -i 'Listening for incoming' "$LOG" 2>/dev/null | tail -n1)"
  if [ -n "$line" ]; then
    echo "  $line"
    case "$line" in
      *ax25+linux*) echo "  [!] sta ascoltando su ax25+linux (kernel AX.25), non su AGWPE!" ;;
    esac
  else
    echo "  [!] nessuna riga 'Listening for incoming' nel log (listener non partito)"
  fi
else
  echo "  [!] nessun log: $LOG"
fi

echo
echo "== Ultimi eventi =="
tail -n 8 "$LOG" 2>/dev/null || true
