"""Winlink via Pat: form ICS-213 (General Message) + invio rapido con ``pat``.

Flusso:
1. ``build_ics213()``  → testo del form + file in ``~/.local/state/packetradio/winlink/``
2. ``compose()``       → ``pat compose -s <ogg> [-a file] <dest>`` (corpo da stdin)
                          → il messaggio finisce nella **outbox** di Pat
3. ``connect()``       → ``pat connect ax25:///RMCALL`` (o alias, es. ``telnet``)
                          → trasmette l'outbox e scarica la posta in arrivo
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from .config import STATE_DIR, call_with_ssid

GZIP_ENV = {"GZIP_EXPERIMENT": "0"}   # evita "Bad checksum" del gzip sperimentale di Pat


def outbox_dir() -> Path:
    """Cartella dei form Winlink generati (fuori dal repo)."""
    return STATE_DIR / "winlink"


def pat_exe():
    """Percorso dell'eseguibile ``pat`` (PATH o ~/.local/bin) o None."""
    e = shutil.which("pat")
    if e:
        return e
    local = Path.home() / ".local" / "bin" / "pat"
    return str(local) if local.is_file() and os.access(local, os.X_OK) else None


def _unique(p: Path) -> Path:
    if not p.exists():
        return p
    for i in range(1, 100):
        alt = p.with_name(f"{p.stem}-{i}{p.suffix}")
        if not alt.exists():
            return alt
    return p


def ics213_text(cfg: dict, to: str = "", subject: str = "ICS-213", message: str = "",
                from_name: str = "", date: str | None = None) -> str:
    """Testo del form **ICS-213 General Message** (campi 1..7 standard)."""
    ident = cfg.get("identity", {}) or {}
    me = call_with_ssid(ident.get("callsign"), ident.get("ssid"))
    when = date or time.strftime("%Y-%m-%d %H:%M %Z")
    body = (message or "").rstrip("\n")
    indented = "\n".join("   " + ln for ln in body.splitlines()) if body else "   "
    lines = [
        "ICS 213 - GENERAL MESSAGE",
        "=" * 62,
        f"1. TO:           {to}",
        f"2. FROM:         {from_name or me}",
        f"3. SUBJECT:      {subject}",
        f"4. DATE/TIME:    {when}",
        "5. MESSAGE:",
        indented,
        "6. REPLY:        ",
        "7. SENDER:       " + me
        + (f"   LOCATOR: {ident.get('locator')}" if ident.get("locator") else ""),
        "=" * 62,
    ]
    return "\n".join(lines) + "\n"


def build_ics213(cfg: dict, to: str = "", subject: str = "ICS-213", message: str = "",
                 from_name: str = "", date: str | None = None) -> dict:
    """Crea il form ICS-213 e lo salva in ``outbox_dir()`` (nessuna trasmissione)."""
    if not (to or "").strip():
        return {"ok": False, "detail": "destinatario mancante", "path": "", "text": ""}
    if not (message or "").strip():
        return {"ok": False, "detail": "messaggio mancante", "path": "", "text": ""}
    text = ics213_text(cfg, to=to, subject=subject, message=message,
                       from_name=from_name, date=date)
    try:
        d = outbox_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = _unique(d / f"ICS213-{time.strftime('%Y%m%d-%H%M%S')}.txt")
        p.write_text(text, encoding="utf-8")
    except OSError as e:
        return {"ok": False, "detail": f"salvataggio form fallito: {e}", "path": "", "text": text}
    return {"ok": True, "detail": f"form salvato: {p}", "path": str(p), "text": text}


def _run(args: list[str], stdin_text: str | None = None, timeout: int = 30) -> dict:
    """Esegue ``pat`` con GZIP_EXPERIMENT=0 (stdin opzionale)."""
    exe = pat_exe()
    if not exe:
        return {"ok": False, "detail": "pat non installato (esegui setup_packet.sh)", "out": ""}
    env = os.environ.copy()
    env.update(GZIP_ENV)
    try:
        p = subprocess.run([exe] + args, input=stdin_text, capture_output=True, text=True,
                           timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": f"timeout ({timeout}s)", "out": ""}
    except OSError as e:
        return {"ok": False, "detail": str(e), "out": ""}
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    return {"ok": p.returncode == 0, "detail": out[-400:] or f"rc={p.returncode}", "out": out}


def compose(cfg: dict, to: str, subject: str, body: str,
            attachments: list[str] | None = None, from_addr: str = "",
            timeout: int = 30) -> dict:
    """Posta un messaggio nella outbox di Pat: ``pat compose -s <ogg> [-a f] <dest>``.

    Senza opzioni ``pat compose`` e' interattivo; con ``-s`` legge il corpo da stdin.
    """
    to_list = [t.strip() for t in str(to or "").replace(";", ",").split(",") if t.strip()]
    if not to_list:
        return {"ok": False, "detail": "destinatario mancante"}
    args = ["compose", "-s", subject or "(senza oggetto)"]
    if from_addr:
        args += ["-r", from_addr]
    for a in (attachments or []):
        if a and Path(a).is_file():
            args += ["-a", str(a)]
    args += to_list
    r = _run(args, stdin_text=body or "<No message body>\n", timeout=timeout)
    if r["ok"]:
        return {"ok": True, "detail": "messaggio in outbox Pat"}
    return {"ok": False, "detail": r["detail"]}


def connect_target(cfg: dict, gateway: str | None = None, alias: str | None = None,
                   url: str | None = None) -> str:
    """URL/alias da passare a ``pat connect``.

    ``url`` (contiene ``://``) vince; poi ``gateway`` (``RMCALL`` → ``ax25:///RMCALL``),
    poi ``alias`` (es. ``telnet``); default dal profilo (``winlink.gateway`` /
    ``winlink.alias``).
    """
    w = (cfg or {}).get("winlink") or {}
    if url:
        return str(url).strip()
    gw = (gateway or w.get("gateway") or "").strip()
    if gw:
        return gw if "://" in gw else f"ax25:///{gw}"
    al = (alias or w.get("alias") or "").strip()
    return al or "telnet"


def connect(cfg: dict, gateway: str | None = None, alias: str | None = None,
            url: str | None = None, timeout: int | None = None) -> dict:
    """Connessione rapida: ``pat connect <target>`` (trasmette l'outbox, scarica la posta)."""
    target = connect_target(cfg, gateway=gateway, alias=alias, url=url)
    if timeout is None:
        timeout = ((cfg or {}).get("winlink") or {}).get("connect_timeout") or 240
    try:
        timeout = int(timeout)
    except (TypeError, ValueError):
        timeout = 240
    r = _run(["connect", target], timeout=timeout)
    if r["ok"]:
        return {"ok": True, "detail": f"connesso a {target}", "out": r["out"]}
    return {"ok": False, "detail": f"connect {target} fallito: {r['detail']}", "out": r["out"]}


def rms(cfg: dict, mode: str = "ax25", band: str = "2m", force: bool = False,
        timeout: int = 30) -> dict:
    """Elenco RMS: ``pat rmslist -m ax25 -b 2m`` (``force`` = riscarica la lista)."""
    args = ["rmslist", "-m", mode, "-b", band] + (["-d"] if force else [])
    r = _run(args, timeout=timeout)
    lines = [ln for ln in r["out"].splitlines() if ln.strip()]
    return {"ok": r["ok"], "lines": lines,
            "detail": r["detail"] if not r["ok"] else f"{len(lines)} RMS in elenco"}


def send_ics213(cfg: dict, to: str, subject: str = "ICS-213", message: str = "",
                from_name: str = "", attach_form: bool = False, post: bool = True,
                connect_now: bool = False, gateway: str | None = None,
                timeout: int | None = None) -> dict:
    """Form ICS-213 completo: salva il form, lo posta in outbox e (opzionale) connette."""
    form = build_ics213(cfg, to=to, subject=subject, message=message, from_name=from_name)
    if not form["ok"]:
        return form
    res = {"ok": True, "path": form["path"], "text": form["text"], "detail": form["detail"]}
    if post:
        c = compose(cfg, to, subject, form["text"],
                    attachments=[form["path"]] if attach_form else None, timeout=timeout or 30)
        res["detail"] += " | " + (("outbox: " + c["detail"]) if c["ok"]
                                  else ("outbox FAIL: " + c["detail"]))
        res["ok"] = res["ok"] and c["ok"]
    if connect_now and res["ok"]:
        k = connect(cfg, gateway=gateway, timeout=timeout)
        res["detail"] += " | " + k["detail"]
        res["ok"] = res["ok"] and k["ok"]
    return res
