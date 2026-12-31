"""Sistema multilingua (i18n): chiavi + file JSON (it, en, ru)."""
from __future__ import annotations

import json
import os
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
LANGUAGES = {"it": "Italiano", "en": "English", "ru": "Русский"}
DEFAULT = "it"
_FALLBACK = "en"

_cache: dict = {}
_current = None


def _load(lang: str) -> dict:
    if lang in _cache:
        return _cache[lang]
    data: dict = {}
    p = LOCALES_DIR / f"{lang}.json"
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            data = {}
    _cache[lang] = data
    return data


def detect_lang(cfg_lang: str | None = None) -> str:
    lang = os.environ.get("PACKETRADIO_LANG") or cfg_lang or DEFAULT
    lang = str(lang).split(".")[0].lower()[:2]
    return lang if lang in LANGUAGES else DEFAULT


def set_lang(lang: str) -> str:
    global _current
    _current = detect_lang(lang)
    return _current


def current() -> str:
    return _current or detect_lang()


def has(key: str) -> bool:
    lang = current()
    return key in _load(lang) or key in _load(_FALLBACK)


def t(key: str, **kw) -> str:
    lang = current()
    txt = _load(lang).get(key)
    if txt is None:
        txt = _load(_FALLBACK).get(key, key)
    if kw:
        try:
            txt = txt.format(**kw)
        except (KeyError, IndexError, ValueError):
            pass
    return txt
