"""Test PTT e audio (per la sezione Periferiche)."""
from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import tempfile
import wave

from .hardware import cm108_devices


def _ptt_hid(cfg: dict) -> tuple[str, int]:
    """Ricava (hidraw, gpio) dalla config o dal rilevamento cm108."""
    raw = (cfg.get("audio") or {}).get("ptt_hid") or ""
    parts = raw.split()
    hid = parts[0] if parts else ""
    gpio = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 3
    if hid:
        return hid, gpio
    devs = cm108_devices()
    if not devs:
        return "", gpio
    want = (cfg.get("audio") or {}).get("device", "")
    dev = next((d for d in devs if d["plughw"] == want), devs[0])
    return dev["hid"], gpio


def test_ptt(cfg: dict, seconds: float = 2.0) -> dict:
    """Fa trasmettere la radio per ~seconds (lampeggio PTT) secondo il metodo in config."""
    ptt = ((cfg.get("audio") or {}).get("ptt") or "CM108").upper()
    if "CM108" in ptt:
        if not shutil.which("cm108"):
            return {"ok": False, "method": "cm108", "detail": "comando 'cm108' non installato"}
        hid, gpio = _ptt_hid(cfg)
        if not hid:
            return {"ok": False, "method": "cm108", "detail": "nessun dispositivo CM108 GPIO trovato"}
        try:
            p = subprocess.run(["timeout", str(seconds), "cm108", hid, str(gpio)],
                               capture_output=True, text=True, timeout=seconds + 3)
        except (OSError, subprocess.SubprocessError) as e:
            return {"ok": False, "method": "cm108", "detail": str(e)}
        out = (p.stdout or "") + (p.stderr or "")
        ok = "WRITE ERROR" not in out
        return {"ok": ok, "method": f"cm108 {hid} gpio{gpio}", "detail": out.strip()[:200] or "ok"}
    if "HAMLIB" in ptt or "RIGCTL" in ptt:
        if not shutil.which("rigctl"):
            return {"ok": False, "method": "rigctl", "detail": "rigctl non installato"}
        model = (cfg.get("audio") or {}).get("rig_model", "2")
        try:
            subprocess.run(["rigctl", "-m", str(model), "T", "1"], timeout=4)
            import time
            time.sleep(seconds)
            subprocess.run(["rigctl", "-m", str(model), "T", "0"], timeout=4)
        except (OSError, subprocess.SubprocessError) as e:
            return {"ok": False, "method": "rigctl", "detail": str(e)}
        return {"ok": True, "method": f"rigctl -m {model}", "detail": "PTT on/off"}
    return {"ok": False, "method": ptt, "detail": "metodo PTT non testabile automaticamente"}


def test_tone(cfg: dict, seconds: float = 1.0, freq: int = 1000) -> dict:
    """Riproduce un tono (1 kHz) sulla scheda audio configurata (test audio/Digirig)."""
    if not shutil.which("aplay"):
        return {"ok": False, "detail": "aplay non installato"}
    dev = (cfg.get("audio") or {}).get("device", "")
    rate, amp = 48000, 12000
    n = int(rate * seconds)
    frames = bytearray()
    for i in range(n):
        frames += struct.pack("<h", int(amp * math.sin(2 * math.pi * freq * i / rate)))
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(frames))
        p = subprocess.run(["aplay", "-q", "-D", dev, path],
                           capture_output=True, text=True, timeout=seconds + 4)
        ok = p.returncode == 0
        detail = ((p.stdout or "") + (p.stderr or "")).strip()[:200] or f"tono {freq}Hz su {dev}"
        return {"ok": ok, "detail": detail}
    except (OSError, subprocess.SubprocessError, wave.Error) as e:
        return {"ok": False, "detail": str(e)}
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
