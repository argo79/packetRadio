"""Test PTT e audio (per la sezione Periferiche)."""
from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import tempfile
import time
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


def cm108_write(hid: str, gpio: int, state: int) -> None:
    """Scrive il report HID CM108 (5 byte) per il GPIO (1..8).

    Da Direwolf src/cm108.c: iomask = 1<<(num-1), iodata = state<<(num-1),
    report = [0, 0, iodata, iomask, 0]. PTT = stato 1 (livello alto).
    """
    mask = 1 << (gpio - 1)
    data = (1 if state else 0) << (gpio - 1)
    report = bytes((0, 0, data, mask, 0))
    fd = os.open(hid, os.O_WRONLY)
    try:
        n = os.write(fd, report)
    finally:
        os.close(fd)
    if n != len(report):
        raise OSError(f"write HID incompleto ({n}/{len(report)})")


def release(cfg: dict) -> dict:
    """Forza il PTT OFF (GPIO basso). Utile se il PTT resta chiuso."""
    hid, gpio = _ptt_hid(cfg)
    if not hid:
        return {"ok": False, "method": "cm108", "detail": "nessun dispositivo CM108/GPIO trovato"}
    try:
        cm108_write(hid, gpio, 0)
    except OSError as e:
        return {"ok": False, "method": f"cm108 {hid} gpio{gpio}", "detail": str(e)}
    return {"ok": True, "method": f"cm108 {hid} gpio{gpio}", "detail": "PTT OFF"}


def test_ptt(cfg: dict, seconds: float = 2.0) -> dict:
    """Fa trasmettere la radio per ~seconds (lampeggio PTT) secondo il metodo in config."""
    ptt = ((cfg.get("audio") or {}).get("ptt") or "CM108").upper()
    if "CM108" in ptt:
        hid, gpio = _ptt_hid(cfg)
        if not hid:
            return {"ok": False, "method": "cm108", "detail": "nessun dispositivo CM108 GPIO trovato"}
        try:
            cm108_write(hid, gpio, 1)  # PTT ON
            time.sleep(max(0.1, seconds))
        except OSError as e:
            return {"ok": False, "method": f"cm108 {hid} gpio{gpio}", "detail": str(e)}
        finally:
            try:
                cm108_write(hid, gpio, 0)  # PTT OFF (sempre, anche su errore)
            except OSError:
                pass
        return {"ok": True, "method": f"cm108 {hid} gpio{gpio}", "detail": f"ON {seconds}s -> OFF"}
    if "HAMLIB" in ptt or "RIGCTL" in ptt:
        if not shutil.which("rigctl"):
            return {"ok": False, "method": "rigctl", "detail": "rigctl non installato"}
        model = (cfg.get("audio") or {}).get("rig_model", "2")
        try:
            subprocess.run(["rigctl", "-m", str(model), "T", "1"], timeout=4)
            time.sleep(seconds)
        except (OSError, subprocess.SubprocessError) as e:
            return {"ok": False, "method": "rigctl", "detail": str(e)}
        finally:
            try:
                subprocess.run(["rigctl", "-m", str(model), "T", "0"], timeout=4)
            except (OSError, subprocess.SubprocessError):
                pass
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
