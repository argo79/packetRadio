"""Bus di eventi minimale (pub/sub in-process) per disaccoppiare GUI e backend."""
from __future__ import annotations

import threading

_lock = threading.Lock()
_subs: dict = {}


def subscribe(topic: str, fn) -> None:
    with _lock:
        _subs.setdefault(topic, []).append(fn)


def publish(topic: str, data=None) -> None:
    """topic es. 'component.started', 'component.stopped', 'kiss.frame'."""
    with _lock:
        fns = list(_subs.get(topic, [])) + list(_subs.get("*", []))
    for fn in fns:
        try:
            fn(topic, data)
        except Exception:  # noqa: BLE001
            pass
