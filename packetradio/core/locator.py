"""Locator Maidenhead (grid square) <-> lat/lon + distanza/bearing tra stazioni.

Usato dalla lista stazioni APRS (TUI/GUI) e dalla mappa per mostrare
"distanza + direzione" rispetto al locator dell'operatore (`identity.locator`).
"""
from __future__ import annotations

import math
import re

R_EARTH_KM = 6371.0088
CARDINALS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
             "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def maidenhead_to_latlon(loc: str):
    """(lat, lon) del **centro** del grid Maidenhead ``loc`` (4/6/8 caratteri) o None.

    - campo (2 car.): 20 gradi di longitudine x 10 di latitudine
    - quadrato (2 cifre): 2 gradi x 1 grado
    - subsquare (2 lettere, 24x24): 2/24 x 1/24 di grado
    - esteso (2 cifre, 10x10): 2/240 x 1/240 di grado
    """
    s = re.sub(r"[^A-Za-z0-9]", "", loc or "").upper()
    if len(s) < 4:
        return None
    if not ("A" <= s[0] <= "R" and "A" <= s[1] <= "R"):
        return None
    if not (s[2].isdigit() and s[3].isdigit()):
        return None
    lon = (ord(s[0]) - ord("A")) * 20.0 - 180.0 + int(s[2]) * 2.0
    lat = (ord(s[1]) - ord("A")) * 10.0 - 90.0 + int(s[3]) * 1.0
    dlon, dlat = 2.0, 1.0
    if len(s) >= 6 and s[4].isalpha() and s[5].isalpha():
        lon += (ord(s[4]) - ord("A")) * dlon / 24.0
        lat += (ord(s[5]) - ord("A")) * dlat / 24.0
        dlon, dlat = dlon / 24.0, dlat / 24.0
        if len(s) >= 8 and s[6].isdigit() and s[7].isdigit():
            lon += int(s[6]) * dlon / 10.0
            lat += int(s[7]) * dlat / 10.0
            dlon, dlat = dlon / 10.0, dlat / 10.0
    return lat + dlat / 2.0, lon + dlon / 2.0


def latlon_to_maidenhead(lat: float, lon: float, precision: int = 6) -> str:
    """Grid Maidenhead di (lat, lon). ``precision``: 4, 6 (default) o 8 caratteri."""
    lat = max(-90.0, min(90.0, float(lat)))
    lon = max(-180.0, min(180.0, float(lon)))
    lon2, lat2 = lon + 180.0, lat + 90.0
    f1 = int(lon2 // 20.0)
    f2 = int(lat2 // 10.0)
    lon2 -= f1 * 20.0
    lat2 -= f2 * 10.0
    out = chr(ord("A") + f1) + chr(ord("A") + f2)
    if precision <= 2:
        return out
    s1, s2 = int(lon2 // 2.0), int(lat2 // 1.0)
    out += f"{s1}{s2}"
    lon2 -= s1 * 2.0
    lat2 -= s2 * 1.0
    if precision <= 4:
        return out
    dlon, dlat = 2.0 / 24.0, 1.0 / 24.0
    out += chr(ord("A") + int(lon2 // dlon)) + chr(ord("A") + int(lat2 // dlat))
    lon2 -= int(lon2 // dlon) * dlon
    lat2 -= int(lat2 // dlat) * dlat
    if precision <= 6:
        return out
    dlon, dlat = dlon / 10.0, dlat / 10.0
    out += f"{int(lon2 // dlon)}{int(lat2 // dlat)}"
    return out


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distanza in km (haversine) tra due punti in gradi decimali."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * R_EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Azimut (gradi, 0=N, 90=E) dal punto 1 al punto 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def cardinal(deg: float) -> str:
    """Rosa dei venti a 16 punte (N, NNE, NE, ...)."""
    return CARDINALS[int(((float(deg) % 360.0) + 11.25) // 22.5) % 16]


def origin(cfg: dict):
    """(lat, lon) dell'operatore: `identity.lat/lon` (decimali) o dal QRA `identity.locator`.

    Le coordinate esplicite (se impostate) hanno la precedenza sul grid Maidenhead.
    """
    try:
        ident = cfg.get("identity", {}) or {}
    except AttributeError:
        ident = {}
    lat, lon = ident.get("lat"), ident.get("lon")
    if lat not in (None, "") and lon not in (None, ""):
        try:
            return float(lat), float(lon)
        except (TypeError, ValueError):
            pass
    loc = ident.get("locator") or ""
    return maidenhead_to_latlon(loc) if loc else None


def rel(home, lat: float, lon: float) -> dict:
    """Distanza/bearing di (lat, lon) rispetto a ``home`` = (lat, lon) o None."""
    if not home:
        return {}
    d = distance_km(home[0], home[1], lat, lon)
    b = bearing_deg(home[0], home[1], lat, lon)
    return {"km": d, "bearing": b, "card": cardinal(b)}


def fmt_rel(r: dict) -> str:
    """' 12.3km  45° NE' (o stringa vuota se ``r`` e' vuoto)."""
    if not r:
        return ""
    return f"{r['km']:7.1f}km {r['bearing']:3.0f}° {r['card']:<3}"


def sort_by_distance(stations: dict, home) -> list:
    """Stazioni (dict call -> staz) ordinate per distanza da ``home`` (se presente)."""
    vals = list(stations.values())
    if not home:
        return sorted(vals, key=lambda s: str(s.get("call", "")))
    return sorted(vals, key=lambda s: distance_km(home[0], home[1],
                                                  s.get("lat", 0.0), s.get("lon", 0.0)))
