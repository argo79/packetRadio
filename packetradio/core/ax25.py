"""AX.25 / packet IP (ax0): up/down tramite configs/ax25_up.sh (sudo)."""
from __future__ import annotations

import shutil
import subprocess

from .gen import repo_root


def script_path():
    return repo_root() / "configs" / "ax25_up.sh"


def _run(action: str, timeout: int = 90, cfg: dict | None = None) -> dict:
    script = script_path()
    if not script.is_file():
        return {"ok": False, "detail": f"script mancante: {script}"}
    if not shutil.which("sudo"):
        return {"ok": False, "detail": "sudo non trovato"}
    if cfg is not None:
        # riallinea packetnet.conf (KISS_PORT dell'istanza Direwolf selezionata) prima di up/down
        try:
            from . import gen as _gen
            _gen.sync_on_start(cfg)
        except Exception:  # noqa: BLE001
            pass
    try:
        p = subprocess.run(["sudo", "-n", str(script), action],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": "timeout"}
    except OSError as e:
        return {"ok": False, "detail": str(e)}
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    ok = p.returncode == 0
    if not ok and "password" in out.lower():
        out = (out + " | serve sudo senza password: esegui setup_packet.sh (regola sudoers) "
                     "oppure 'sudo configs/ax25_up.sh' una volta").strip()
    return {"ok": ok, "detail": out[-500:] or f"rc={p.returncode}"}


def up(cfg: dict | None = None) -> dict:
    return _run("up", cfg=cfg)


def down(cfg: dict | None = None) -> dict:
    return _run("down", cfg=cfg)
