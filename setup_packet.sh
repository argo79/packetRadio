#!/usr/bin/env bash
#===============================================================================
#  setup_packet.sh — Packet Radio Toolkit installer (Linux)
#===============================================================================
#  Installa e predispone tutto il necessario per fare packet radio con un
#  soundcard TNC (es. Digirig Lite + Baofeng), coprendo i punti 3–8:
#
#     3. Direwolf            software TNC / APRS / iGate / KISS
#     4. Stack AX.25         ax25-tools, ax25-apps, linpac, soundmodem
#     5. tncattach           IP sopra packet radio (KISS -> interfaccia di rete)
#     6. Reticulum (RNS)     mesh networking via KISS
#     7. Pat                 e-mail Winlink over packet
#     8. Extra               QtTermTCP, FLdigi, WSJT-X, Xastir
#
#  Target : Debian / Ubuntu (testato su Ubuntu 24.04 x86_64)
#  Uso    : bash setup_packet.sh [OPZIONI]
#
#   --minimal    salta gli extra pesanti (fldigi, wsjtx, xastir)
#   --dry-run    mostra il piano di installazione senza eseguire nulla
#   -h|--help    mostra questo aiuto
#===============================================================================

set -euo pipefail

# ------------------------------- Configurazione ------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="${HOME}/packetradio-src"
REAL_USER="${SUDO_USER:-$USER}"

# Identità stazione (chiesta da prompt_identity, salvata nel config generale)
QRA=""
LAT=""
LON=""

# Colori (solo se stdout è un terminale)
if [[ -t 1 ]]; then
  C_RED=$'\033[0;31m'; C_GRN=$'\033[0;32m'; C_YEL=$'\033[0;33m'
  C_CYN=$'\033[0;36m'; C_BLD=$'\033[1m'; C_RST=$'\033[0m'
else
  C_RED=""; C_GRN=""; C_YEL=""; C_CYN=""; C_BLD=""; C_RST=""
fi

info()  { printf '%s\n' "${C_CYN}[INFO]${C_RST} $*"; }
ok()    { printf '%s\n' "${C_GRN}[ OK ]${C_RST} $*"; }
warn()  { printf '%s\n' "${C_YEL}[WARN]${C_RST} $*"; }
err()   { printf '%s\n' "${C_RED}[ERR ]${C_RST} $*"; }
step()  { printf '\n%s\n' "${C_BLD}==> $*${C_RST}"; }

have()  { command -v "$1" >/dev/null 2>&1; }

# ------------------------------- Argomenti -----------------------------------
MINIMAL=0
DRY_RUN=0
UPGRADE=0

usage() {
  cat <<EOF
Uso: bash setup_packet.sh [OPZIONI]

Installa il toolkit packet radio (Direwolf, AX.25, tncattach, Reticulum,
Pat/Winlink, QtTermTCP ed extra) per un soundcard TNC su Linux.

Opzioni:
  --minimal    salta gli extra pesanti (fldigi, wsjtx, xastir)
  --upgrade    aggiorna il sistema (apt-get update + upgrade) prima di installare
  --dry-run    mostra il piano senza eseguire nulla
  -h, --help   mostra questo aiuto
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --minimal) MINIMAL=1 ;;
    --upgrade) UPGRADE=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) usage; exit 0 ;;
    *) err "Opzione sconosciuta: $1"; usage; exit 2 ;;
  esac
  shift
done

# ------------------------------- Piano (dry-run) -----------------------------
plan() {
  cat <<EOF

  Piano di installazione (utente: ${REAL_USER}):

   1. apt update + pacchetti core:
      direwolf, ax25-tools, ax25-apps, libax25(-dev), soundmodem, linpac,
      git, build-essential, curl, wget, ca-certificates, pipx, net-tools,
      usbutils, librerie Qt5 (per QtTermTCP)
   2. Extra (saltati con --minimal): fldigi, wsjtx, xastir
   3. Gruppi utente: dialout (seriale), audio (ALSA)
   4. tncattach     compilato da sorgente -> /usr/local/sbin
   5. Pat (Winlink) .deb da GitHub releases
   6. QtTermTCP     binario da cantab.net -> /usr/local/bin
   7. Reticulum rns via pipx -> ~/.local/bin/rnsd
   8. SDR/ADS-B (saltati con --minimal): rtl-sdr, rtl_433, gqrx, dump1090,
      collettore readsb + visualizzatore tar1090 (per feed ADS-B remoto 30003/30005)
   9. Template      direwolf.conf.example in ${SCRIPT_DIR}
  10. Identità      chiede QRA + coordinate → config generale (identity.locator/lat/lon)
                    e posiziona readsb/tar1090 (--lat/--lon)

   Opzioni: --upgrade (apt-get upgrade) · --minimal

EOF
}

if [[ ${DRY_RUN} -eq 1 ]]; then
  plan
  exit 0
fi

if [[ ${EUID} -eq 0 ]]; then
  warn "Script eseguito come root: rns/pipx verranno installati per root."
  warn "Preferisci eseguirlo come utente normale (sudo verrà chiesto al bisogno)."
fi

# ------------------------------- Funzioni di installazione -------------------
CORE_PKGS="direwolf ax25-tools ax25-apps libax25 libax25-dev soundmodem linpac git build-essential cmake curl wget ca-certificates pipx net-tools usbutils psmisc socat libqt5serialport5 libqt5core5a libqt5gui5 libqt5widgets5"
EXTRA_PKGS="fldigi wsjtx xastir"
SDR_PKGS="rtl-sdr rtl-433 soapysdr-tools gqrx-sdr dump1090-mutability"

install_tncattach() {
  step "tncattach (IP over packet radio)"
  if have tncattach; then ok "tncattach già presente ($(command -v tncattach))"; return 0; fi
  mkdir -p "${BUILD_DIR}"
  if [[ ! -d "${BUILD_DIR}/tncattach" ]]; then
    git clone --depth 1 https://github.com/markqvist/tncattach.git "${BUILD_DIR}/tncattach"
  fi
  ( cd "${BUILD_DIR}/tncattach" && make && sudo make install )
  ok "tncattach installato: $(command -v tncattach)"
}

install_pat() {
  step "Pat (Winlink — e-mail over packet)"
  if have pat; then ok "pat già presente"; return 0; fi
  local patarch
  case "$(uname -m)" in
    x86_64)  patarch="amd64" ;;
    aarch64) patarch="arm64" ;;
    armv7l)  patarch="armhf" ;;
    *)       patarch="amd64"; warn "Architettura sconosciuta, assumo amd64" ;;
  esac
  info "Scarico l'ultima release di Pat (${patarch})..."
  local json url
  json=$(curl -fsSL https://api.github.com/repos/la5nta/pat/releases/latest) || {
    warn "Impossibile contattare GitHub. Installa Pat manualmente da https://github.com/la5nta/pat/releases"
    return 0
  }
  url=$(printf '%s' "$json" | sed -n "s/.*\"browser_download_url\": \"\([^\"]*linux_${patarch}\\.deb\)\".*/\\1/p" | head -n1)
  if [[ -z "$url" ]]; then
    warn "Nessun .deb trovato per ${patarch}. Installa manualmente da https://github.com/la5nta/pat/releases"
    return 0
  fi
  info "Download: ${url}"
  if curl -fL "$url" -o /tmp/pat.deb; then
    if sudo apt-get install -y /tmp/pat.deb; then
      ok "Pat installato ($(pat version 2>/dev/null || true))"
    else
      warn "Installazione .deb di Pat fallita."
    fi
  else
    warn "Download Pat fallito. Installa manualmente da https://github.com/la5nta/pat/releases"
  fi
}

install_qttermtcp() {
  step "QtTermTCP (terminale packet)"
  if have qttermtcp; then ok "qttermtcp già presente"; return 0; fi
  local qfile
  case "$(uname -m)" in
    x86_64)       qfile="QtTermTCP64" ;;
    aarch64|arm*) qfile="piQtTermTCP64" ;;
    *)            qfile="QtTermTCP64" ;;
  esac
  local url="https://www.cantab.net/users/john.wiseman/Downloads/${qfile}"
  info "Download: ${url}"
  if curl -fL "$url" -o /tmp/QtTermTCP; then
    chmod +x /tmp/QtTermTCP
    sudo install -m 0755 /tmp/QtTermTCP /usr/local/bin/qttermtcp
    local missing
    missing=$(ldd /usr/local/bin/qttermtcp 2>/dev/null | grep -i "not found" || true)
    if [[ -n "$missing" ]]; then
      warn "Librerie mancanti per QtTermTCP (installa i pacchetti Qt corrispondenti):"
      printf '%s\n' "$missing" | sed 's/^/      /'
    fi
    ok "QtTermTCP installato in /usr/local/bin/qttermtcp"
  else
    warn "Download QtTermTCP fallito. Scarica manualmente da https://www.cantab.net/users/john.wiseman/Downloads/"
  fi
}

install_reticulum() {
  step "Reticulum (RNS) via pipx"
  if ! have pipx; then
    info "pipx non trovato, lo installo..."
    sudo apt-get install -y pipx
  fi
  pipx ensurepath >/dev/null 2>&1 || true
  if [[ -x "${HOME}/.local/bin/rnsd" ]] || have rnsd; then
    ok "rns già installato"
    return 0
  fi
  info "Installazione di rns (può richiedere qualche minuto)..."
  pipx install rns
  ok "Reticulum installato (rnsd in ~/.local/bin)"
}

install_start_script() {
  step "Installo start_packet.sh in /usr/local/bin/start_packet"
  local src="${SCRIPT_DIR}/configs/start_packet.sh"
  if [[ -f "$src" ]]; then
    sudo install -m 0755 "$src" /usr/local/bin/start_packet
    ok "start_packet installato: /usr/local/bin/start_packet"
  else
    warn "non trovato $src (salto)"
  fi
}

install_yaac() {
  step "YAAC (client APRS) + Java"
  have java  || sudo apt-get install -y default-jre
  have unzip || sudo apt-get install -y unzip
  local dir="${HOME}/yaac"
  if [[ ! -f "${dir}/YAAC.jar" ]]; then
    info "Scarico YAAC (~45 MB) da ka2ddo.org..."
    curl -fL --retry 2 -o /tmp/YAAC.zip https://www.ka2ddo.org/ka2ddo/YAAC.zip
    mkdir -p "$dir"
    if have unzip; then unzip -o -q /tmp/YAAC.zip -d "$dir"; else python3 -m zipfile -e /tmp/YAAC.zip "$dir"; fi
  fi
  local launcher="${HOME}/.local/bin/yaac"
  mkdir -p "$(dirname "$launcher")"
  cat > "$launcher" <<'EOF'
#!/usr/bin/env bash
YAAC_DIR="${YAAC_DIR:-$HOME/yaac}"
cd "$YAAC_DIR" && exec java -jar "$YAAC_DIR/YAAC.jar" "$@"
EOF
  chmod +x "$launcher"
  sudo install -m 0755 "$launcher" /usr/local/bin/yaac 2>/dev/null || true
  ok "YAAC pronto: comando 'yaac' (jar in ${dir})"
}

copy_template() {
  local tpl="$1" dst="$2"
  if [[ -f "$dst" ]]; then
    ok "config già presente: $dst"
  else
    mkdir -p "$(dirname "$dst")"
    cp "$tpl" "$dst"
    warn "creato $dst dal template → MODIFICA i tuoi valori (MYCALL / IP / coordinate / passcode)."
  fi
}

install_configs() {
  step "Configurazioni personali (template → file)"
  local cdir="${SCRIPT_DIR}/configs"
  copy_template "$cdir/direwolf.conf.example"             "$HOME/direwolf.conf"
  copy_template "$cdir/direwolf-packet-2400.conf.example" "$HOME/.config/packetradio/direwolf-packet-2400.conf"
  copy_template "$cdir/pat-config.json.example"           "$HOME/.config/pat/config.json"
  copy_template "$cdir/packetnet.conf.example"            "$HOME/.config/packetradio/packetnet.conf"
  copy_template "$cdir/reticulum-kiss-interface.txt.example" "$HOME/.config/packetradio/reticulum-kiss-interface.txt"
  chmod +x "$cdir/pat-setup.sh" 2>/dev/null || true
  info "Pat/Winlink: lancia  configs/pat-setup.sh  (interattivo: dati + periferica) per configurare ~/.config/pat/config.json."
  info "Reticulum: aggiungi configs/reticulum-kiss-interface.txt.example a ~/.reticulum/config (cambiando il callsign)."
  info "App di controllo:  packetradio-gui  (oppure packetradio / packetradio-tui; vedi docs/CONTROL.md)."
}

install_app() {
  step "packetRadio Control (comandi: packetradio / packetradio-gui / packetradio-tui)"
  if ! have pipx; then
    info "pipx non trovato, lo installo..."
    sudo apt-get install -y pipx
  fi
  pipx ensurepath >/dev/null 2>&1 || true
  if command -v packetradio >/dev/null 2>&1 || [[ -x "${HOME}/.local/bin/packetradio" ]]; then
    ok "comandi packetradio* già installati"
  else
    info "Installazione app (pipx install -e ${SCRIPT_DIR})..."
    pipx install -e "${SCRIPT_DIR}" || warn "pipx install fallito (riprova a mano: pipx install -e ${SCRIPT_DIR})"
  fi
  pipx inject packetradio-control textual >/dev/null 2>&1 || true

  local bin="${HOME}/.local/bin/packetradio-gui"
  [[ -x "$bin" ]] || bin="$(command -v packetradio-gui 2>/dev/null || true)"
  local appdir="${HOME}/.local/share/applications"
  mkdir -p "$appdir"
  cat > "${appdir}/packetradio-gui.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=packetRadio Control
Comment=Dashboard packet radio (GUI)
Exec=${bin}
Terminal=false
Categories=HamRadio;Network;
EOF
  ok "GUI nel menu applicazioni: packetradio-gui.desktop (doppio clic)"
  info "Comandi: packetradio (CLI) · packetradio-gui (GUI) · packetradio-tui (terminale)"
}

install_sudoers() {
  step "Sudoers: ax25_up.sh senza password (pulsanti AX.25/IP in TUI/GUI)"
  local script="${SCRIPT_DIR}/configs/ax25_up.sh"
  local rule="/etc/sudoers.d/packetradio"
  if [[ -f "$rule" ]] && sudo grep -qF "ax25_up.sh" "$rule" 2>/dev/null; then
    ok "sudoers gia' configurato: $rule"
    return 0
  fi
  printf '%s ALL=(root) NOPASSWD: %s *\n' "${REAL_USER}" "${script}" | sudo tee "$rule" >/dev/null
  printf '%s ALL=(root) NOPASSWD: /usr/sbin/gpsd *, /usr/bin/pkill -x gpsd\n' "${REAL_USER}" | sudo tee -a "$rule" >/dev/null
  sudo chmod 0440 "$rule"
  if sudo visudo -cf "$rule" >/dev/null 2>&1; then
    ok "sudoers: $rule"
  else
    warn "visudo: controlla $rule (potrebbe essere ignorato)"
  fi
}

summary() {
  cat <<EOF

====================================================================
  Installazione completata. Riepilogo e prossimi passi:
====================================================================
 1) Collega il Digirig e individua i device:
       aplay -l        # scheda audio (aggiorna ADEVICE in ~/direwolf.conf)
       cm108           # (se serve) elenca gli HID /dev/hidraw* per il PTT

 2) Avvia Direwolf (config pronta in ~/direwolf.conf):
       nano ~/direwolf.conf          # controlla ADEVICE e MYCALL
       direwolf -c ~/direwolf.conf   # avvia e verifica che decodifichi

 3) Rami d'uso (con Direwolf attivo):
    - KISS  TCP 8001  -> QtTermTCP / tncattach / Reticulum (via socat)
    - AGWPE TCP 8000  -> Pat/Winlink
    - Reticulum :  socat pty,raw,echo=0,link=/tmp/kiss-direwolf tcp:127.0.0.1:8001 &
                   poi enabled=yes nell'interfaccia KISS e avvia rnsd
    - IP packet :  sudo tncattach -T -H localhost -P 8001 --ethernet --mtu 576 --noipv6 --ipv4 10.92.0.10/24
    - Winlink   :  pat configure  (ax25 engine = agwpe -> localhost:8000)

 4) QRA/coordinate (per mappa, APRS e viewer ADS-B tar1090):
       packetradio config set identity.locator JN65CO   # oppure in CONFIGURAZIONE → IDENTITÀ
       packetradio adsb-loc                             # posiziona readsb/tar1090

 5) Se hai aggiunto i gruppi ora, esci e rientra (oppure: newgrp dialout).

====================================================================
EOF
}

# ------------------------------- Esecuzione ----------------------------------
install_sdr() {
  if [[ ${MINIMAL} -eq 1 ]]; then info "Modalità --minimal: salto SDR."; return 0; fi
  step "SDR (rtl-sdr, GQRX, rtl_433, ADS-B, NOAA APT) + blacklist DVB"
  set +e
  sudo apt-get install -y ${SDR_PKGS}
  local rc=$?
  set -e
  [[ $rc -eq 0 ]] || warn "Alcuni pacchetti SDR non disponibili (rtl-433/gqrx/dump1090-mutability/aptdec): verifica universe o compila da sorgente."
  local bl=/etc/modprobe.d/blacklist-rtl.conf
  if [[ ! -f "$bl" ]]; then
    printf '%s\n' 'blacklist dvb_usb_rtl28xxu' | sudo tee "$bl" >/dev/null || true
    ok "Blacklist dvb_usb_rtl28xxu installata: $bl"
  else
    ok "Blacklist già presente: $bl"
  fi
  # regola udev RTL-SDR (accesso al dongle senza root: gruppo plugdev)
  local rule=/etc/udev/rules.d/rtl-sdr.rules
  if [[ ! -f "$rule" ]]; then
    sudo tee "$rule" >/dev/null <<'EOF'
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2838", MODE="0660", GROUP="plugdev"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2832", MODE="0660", GROUP="plugdev"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2831", MODE="0660", GROUP="plugdev"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2830", MODE="0660", GROUP="plugdev"
EOF
    ok "regola udev RTL-SDR installata: $rule"
  else
    ok "regola udev RTL-SDR già presente: $rule"
  fi
  if have udevadm; then
    sudo udevadm control --reload-rules || true
    sudo udevadm trigger || true
  fi
  build_aptdec
  install_adsb
}

install_adsb() {
  step "ADS-B: collettore readsb (servizio) + visualizzatore tar1090"
  # --- collettore readsb: NON è nei repo apt -> script ufficiale wiedehopf ---
  if have readsb; then
    ok "readsb già presente ($(command -v readsb))"
  else
    if have wget; then
      info "installo readsb (script wiedehopf adsb-scripts)…"
      set +e
      sudo bash -c "$(wget -qO - https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh)" </dev/null
      set -e
    fi
    if ! have readsb; then
      set +e
      sudo apt-get install -y readsb 2>/dev/null || sudo apt-get install -y dump1090-fa 2>/dev/null
      set -e
    fi
    if have readsb || have dump1090-fa; then
      ok "collettore ADS-B installato ($(command -v readsb || command -v dump1090-fa))"
    else
      warn "readsb non installato automaticamente; comando manuale:"
      info "  sudo bash -c \"\$(wget -qO - https://github.com/wiedehopf/adsb-scripts/raw/master/readsb-install.sh)\""
    fi
  fi

  # --- servizio locale systemd (se non già fornito da readsb/tar1090) ---
  if have readsb && have systemctl; then
    if systemctl list-unit-files 2>/dev/null | grep -q '^readsb\.service'; then
      ok "servizio readsb già fornito dal pacchetto"
    else
      local unit=/etc/systemd/system/readsb.service
      if [[ ! -f "$unit" ]]; then
        sudo tee "$unit" >/dev/null <<EOF
[Unit]
Description=readsb ADS-B receiver (1090 MHz)
After=network.target

[Service]
ExecStart=$(command -v readsb) --device 0 --gain auto --net --net-web-port 8082 --write-json /tmp/readsb --net-api-port 30106
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
        ok "creato servizio systemd: $unit"
      fi
      sudo systemctl daemon-reload || true
    fi
    if sudo systemctl enable --now readsb 2>/dev/null; then
      ok "readsb.service abilitato e avviato (1090 MHz, viewer :8082)"
    else
      warn "readsb.service non avviato (controlla: systemctl status readsb)"
    fi
    # il servizio gira come utente `readsb` (User=readsb): deve stare in plugdev
    local svc_user
    svc_user=$(grep -h '^User=' /etc/systemd/system/readsb.service \
                 /usr/lib/systemd/system/readsb.service 2>/dev/null | head -1 | cut -d= -f2)
    if [[ -n "$svc_user" && "$svc_user" != "root" ]]; then
      if sudo usermod -aG plugdev "$svc_user" 2>/dev/null; then
        ok "utente del servizio readsb ('$svc_user') aggiunto al gruppo plugdev"
      fi
    fi
    if have journalctl && sudo journalctl -u readsb --no-pager -n 20 2>/dev/null \
        | grep -q 'Permission denied'; then
      warn "readsb non accede al dongle SDR (permessi): esegui 'packetradio adsb-perms' (regola udev + plugdev) oppure 'sudo reboot'"
    fi
  fi

  # --- visualizzatore web tar1090 (mappa aerei) ---
  local has_view=0
  { [[ -d /usr/local/share/tar1090 || -d /usr/share/tar1090 ]]; } && has_view=1
  if [[ ${has_view} -eq 1 ]]; then
    ok "tar1090 (visualizzatore aerei) già presente"
    return 0
  fi
  if have wget; then
    info "installo tar1090 (visualizzatore aerei)…"
    set +e
    sudo bash -c "$(wget -qO - https://github.com/wiedehopf/tar1090/raw/master/install.sh)" </dev/null
    local rc=$?
    set -e
    [[ $rc -eq 0 ]] && { has_view=1; ok "tar1090 installato"; }
  fi
  if [[ ${has_view} -eq 0 ]]; then
    warn "tar1090 non installato automaticamente; comando manuale:"
    info "  sudo bash -c \"\$(wget -qO - https://github.com/wiedehopf/tar1090/raw/master/install.sh)\""
  fi
  return 0
}

build_aptdec() {
  step "aptdec (decoder NOAA APT) da sorgente"
  if have aptdec; then ok "aptdec già presente ($(command -v aptdec))"; return 0; fi
  if ! have cmake; then warn "cmake assente: salto aptdec"; return 0; fi
  mkdir -p "${BUILD_DIR}"
  if [[ ! -d "${BUILD_DIR}/aptdec" ]]; then
    git clone --depth 1 https://github.com/Xerbo/aptdec.git "${BUILD_DIR}/aptdec" \
      || { warn "clone aptdec fallito"; return 0; }
  fi
  if ( cd "${BUILD_DIR}/aptdec" && cmake . && make -j"$(nproc)" && sudo make install ); then
    ok "aptdec installato: $(command -v aptdec || echo /usr/local/bin/aptdec)"
  else
    warn "build aptdec fallita (vedi output)."
  fi
}

prompt_identity() {
  step "Identità stazione: QRA (locator) e coordinate"
  local cfg="${HOME}/.config/packetradio/config.json"
  local cur_qra="" cur_lat="" cur_lon=""
  if [[ -f "$cfg" ]] && have python3; then
    local line
    line=$(python3 - "$cfg" <<'PY' 2>/dev/null || true
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    d = {}
i = d.get("identity", {}) or {}
print(i.get("locator", "") or "-", i.get("lat", "") or "-", i.get("lon", "") or "-")
PY
)
    read -r cur_qra cur_lat cur_lon <<< "$line" || true
    [[ "$cur_qra" == "-" ]] && cur_qra=""
    [[ "$cur_lat" == "-" ]] && cur_lat=""
    [[ "$cur_lon" == "-" ]] && cur_lon=""
  fi
  if [[ ! -t 0 ]]; then
    info "nessun terminale interattivo: salto QRA/coordinate (le imposti in CONFIGURAZIONE)."
    return 0
  fi
  local q="" coords=""
  read -r -p "Locator QRA (es. JN65CO)${cur_qra:+ [$cur_qra]}: " q || true
  QRA="${q:-$cur_qra}"
  read -r -p "Coordinate lat,lon decimali (es. 45.6042,12.2083)${cur_lat:+ [$cur_lat,$cur_lon]} [Invio = dal QRA]: " coords || true
  if [[ "$coords" == *,* ]]; then
    LAT="${coords%%,*}"; LON="${coords##*,}"
  elif [[ -n "$cur_lat" && -n "$cur_lon" ]]; then
    LAT="$cur_lat"; LON="$cur_lon"
  fi
  [[ -n "$QRA" ]] && ok "QRA: $QRA"
  [[ -n "$LAT" && -n "$LON" ]] && ok "coordinate: $LAT, $LON"
  return 0
}

apply_identity_to_config() {
  local pr
  pr="$(command -v packetradio 2>/dev/null || echo "${HOME}/.local/bin/packetradio")"
  if [[ ! -x "$pr" ]]; then
    warn "comando packetradio non trovato: QRA/coordinate non salvati nel config"
    return 0
  fi
  step "Salvo QRA/coordinate nel config generale + posiziono readsb/tar1090"
  [[ -n "$QRA" ]] && { "$pr" config set identity.locator "$QRA" >/dev/null 2>&1 || true; }
  [[ -n "$LAT" ]] && { "$pr" config set identity.lat "$LAT" >/dev/null 2>&1 || true; }
  [[ -n "$LON" ]] && { "$pr" config set identity.lon "$LON" >/dev/null 2>&1 || true; }
  if [[ -n "$QRA" || ( -n "$LAT" && -n "$LON" ) ]]; then
    ok "config aggiornato: identity.locator=${QRA:-} lat=${LAT:-} lon=${LON:-}"
    "$pr" adsb-loc || warn "readsb non posizionato: esegui 'packetradio adsb-loc'"
  fi
  return 0
}

main() {
  prompt_identity

  step "Aggiornamento indici apt"
  sudo apt-get update

  if [[ ${UPGRADE} -eq 1 ]]; then
    step "Aggiornamento di sistema (apt-get upgrade)"
    sudo apt-get upgrade -y
  fi

  step "Installazione pacchetti core"
  sudo apt-get install -y ${CORE_PKGS}

  if [[ ${MINIMAL} -eq 0 ]]; then
    step "Installazione extra (fldigi, wsjtx, xastir)"
    set +e
    sudo apt-get install -y ${EXTRA_PKGS}
    local rc=$?
    set -e
    [[ $rc -eq 0 ]] || warn "Alcuni pacchetti extra non installati (verifica i repository universe/multiverse)."
  else
    info "Modalità --minimal: salto gli extra."
  fi

  step "Gruppi utente (dialout per seriale, audio per ALSA)"
  sudo usermod -aG dialout,audio,plugdev "${REAL_USER}" 2>/dev/null || true
  ok "Utente '${REAL_USER}' aggiunto a dialout,audio (ri-loggati per applicare)"

  step "Regola udev PTT (Digirig Lite AB13X 001f:0b21 -> hidraw al gruppo audio)"
  local rule=/etc/udev/rules.d/99-digirig-lite.rules
  if [[ ! -f "$rule" ]]; then
    printf '%s\n' 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="001f", ATTRS{idProduct}=="0b21", GROUP="audio", MODE="0660"' | sudo tee "$rule" >/dev/null
    sudo udevadm control --reload-rules || true
    sudo udevadm trigger || true
    ok "Regola udev installata: $rule"
  else
    ok "Regola udev già presente: $rule"
  fi

  install_tncattach
  install_pat
  install_qttermtcp
  install_reticulum
  install_sdr

  install_start_script
  install_yaac
  install_configs
  install_app
  apply_identity_to_config
  install_sudoers

  summary
}

main
