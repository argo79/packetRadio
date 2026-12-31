"""Cifratura leggera dei segreti nel config (chiave locale, nessuna dipendenza).

I segreti (PSK WiFi, password Winlink) vengono salvati come ``enc:<base64>``
usando una chiave casuale di 32 byte in ``~/.config/packetradio/.key`` (0600).
Se il valore non inizia con ``enc:`` viene restituito così com'è (compatibile con
i vecchi config in chiaro); al primo salvataggio viene cifrato.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path

from . import config as C

PREFIX = "enc:"
KEY_PATH: Path = C.CONFIG_DIR / ".key"


def _key() -> bytes:
    try:
        if KEY_PATH.is_file():
            raw = KEY_PATH.read_bytes().strip()
            if len(raw) >= 32:
                return raw[:32]
    except OSError:
        pass
    raw = secrets.token_bytes(32)
    try:
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(KEY_PATH), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
    except OSError:
        pass
    return raw


def _stream(key: bytes, nonce: bytes, n: int) -> bytes:
    out = b""
    ctr = 0
    while len(out) < n:
        out += hashlib.sha256(key + nonce + ctr.to_bytes(4, "big")).digest()
        ctr += 1
    return out[:n]


def is_encrypted(value: str) -> bool:
    return bool(value) and str(value).startswith(PREFIX)


def encrypt_secret(value: str) -> str:
    """Cifra ``value``; se già cifrato o vuoto lo restituisce invariato."""
    if not value or is_encrypted(value):
        return value
    key = _key()
    nonce = secrets.token_bytes(12)
    data = str(value).encode("utf-8")
    ct = bytes(a ^ b for a, b in zip(data, _stream(key, nonce, len(data))))
    tag = hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]
    return PREFIX + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def decrypt_secret(value: str) -> str:
    """Decifra ``enc:...``; valori in chiaro/vuoti restituiti invariati ('' se corrotto)."""
    if not value or not is_encrypted(value):
        return value or ""
    try:
        raw = base64.urlsafe_b64decode(str(value)[len(PREFIX):].encode("ascii"))
        nonce, tag, ct = raw[:12], raw[12:28], raw[28:]
        key = _key()
        good = hmac.new(key, nonce + ct, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, good):
            return ""
        data = bytes(a ^ b for a, b in zip(ct, _stream(key, nonce, len(ct))))
        return data.decode("utf-8")
    except Exception:  # noqa: BLE001
        return ""
