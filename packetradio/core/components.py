"""Interfaccia formale `Component` per i backend del toolkit.

Ogni backend (Direwolf, Pat, rnsd, YAAC, AX.25) espone lo stesso contratto:
is_running(), start(cfg), stop(), status(cfg), config_path(), logs().
"""
from __future__ import annotations

from . import process, status


class Component:
    key = ""
    label = ""

    def is_running(self) -> bool:
        return process.is_running(self.key)

    def start(self, cfg: dict) -> str:
        return process.start(self.key, cfg)

    def stop(self) -> int:
        return process.stop(self.key)

    def status(self, cfg: dict) -> dict:
        return {"running": self.is_running()}

    def config_path(self):
        return None

    def logs(self):
        from . import monitor
        return monitor.sources().get(self.key)


class Direwolf(Component):
    key = "direwolf"
    label = "Direwolf"

    def start(self, cfg: dict, mode: str | None = None) -> str:
        return process.start_direwolf(cfg, mode)

    def status(self, cfg: dict) -> dict:
        return status.direwolf_status(cfg)

    def config_path(self):
        from .gen import targets
        return targets()["direwolf"]


class Pat(Component):
    key = "pat"
    label = "Pat (Winlink)"

    def start(self, cfg: dict) -> str:
        return process.start_pat(cfg)

    def status(self, cfg: dict) -> dict:
        return status.pat_status(cfg)

    def config_path(self):
        from .gen import targets
        return targets()["pat"]


class Rnsd(Component):
    key = "rnsd"
    label = "Reticulum (rnsd)"

    def status(self, cfg: dict) -> dict:
        return status.rnsd_status(cfg)


class Yaac(Component):
    key = "yaac"
    label = "YAAC (APRS client)"

    def status(self, cfg: dict) -> dict:
        return status.yaac_status(cfg)


class Ax25(Component):
    key = "ax25"
    label = "AX.25 / packet IP (ax0)"

    def is_running(self) -> bool:
        return bool(status.ax25_status({}).get("present"))

    def start(self, cfg: dict) -> str:
        from . import ax25
        return ax25.up().get("detail", "")

    def stop(self) -> int:
        from . import ax25
        ax25.down()
        return 0

    def status(self, cfg: dict) -> dict:
        return status.ax25_status(cfg)

    def config_path(self):
        from .gen import targets
        return targets()["packetnet"]


COMPONENTS = {c.key: c for c in (Direwolf(), Pat(), Rnsd(), Yaac(), Ax25())}


def get(key: str):
    return COMPONENTS.get(key)


def all_keys() -> list[str]:
    return list(COMPONENTS)
