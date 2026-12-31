"""Contatti Reticulum (destination hash) salvati nel config unico."""
from __future__ import annotations


def contacts(cfg: dict) -> list[dict]:
    r = cfg.setdefault("reticulum", {})
    return r.setdefault("contacts", [])


def add_contact(cfg: dict, name: str, destination: str) -> list[dict]:
    name = (name or "").strip()
    destination = (destination or "").strip()
    lst = [c for c in contacts(cfg) if c.get("name") != name]
    if name:
        lst.append({"name": name, "destination": destination})
    cfg["reticulum"]["contacts"] = lst
    return lst


def remove_contact(cfg: dict, name: str) -> list[dict]:
    lst = [c for c in contacts(cfg) if c.get("name") != name]
    cfg["reticulum"]["contacts"] = lst
    return lst


def find_contact(cfg: dict, name: str) -> dict | None:
    for c in contacts(cfg):
        if c.get("name") == name:
            return c
    return None


def resolve(cfg: dict, value: str) -> str:
    """Se ``value`` è il nome di un contatto ritorna il suo destination hash, altrimenti value."""
    c = find_contact(cfg, value)
    return (c or {}).get("destination") or value
