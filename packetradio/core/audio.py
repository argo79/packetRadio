"""Conflitto sulla scheda audio: Direwolf vs altri modem soundcard.

fldigi/flmsg/JS8Call/WSJT-X/FreeDV/QSSTV usano la stessa scheda audio di
Direwolf (es. Digirig): prima di avviarli va fermato Direwolf.
"""
from __future__ import annotations

SOUNDCARD_APPS = ("fldigi", "flmsg", "js8call", "wsjtx", "freedv", "qsstv")


def direwolf_using_audio() -> bool:
    from . import process as P
    return P.is_running("direwolf")


def conflict_for(app_key: str) -> str | None:
    if app_key in SOUNDCARD_APPS and direwolf_using_audio():
        return f"Direwolf sta usando la scheda audio: fermalo prima di avviare {app_key}"
    return None
