"""Sorgenti di tile offline per la mappa web: cartelle XYZ e file MBTiles.

- ``DirSource``     : cartella con ``{z}/{x}/{y}.png`` (slippy XYZ, es. ``maps/OSMTiles``)
- ``MBTilesSource`` : file ``.mbtiles`` (SQLite, tabella ``tiles`` in convenzione **TMS**)
  → il flip Y (TMS→XYZ) e' fatto qui: ``y_tms = (1 << z) - 1 - y``

``layers(cfg)`` restituisce i layer configurati in ``map_layers`` oppure, se vuoto,
quelli rilevati automaticamente in ``map_maps_dir`` (default ``maps/`` nel progetto).
"""
from __future__ import annotations

import math
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DEFAULT_MAPS_DIR = "maps"
_ZOOM_DIR_RE = re.compile(r"^\d+$")
TILE_EXTS = ((".png", "image/png"), (".jpg", "image/jpeg"),
             (".jpeg", "image/jpeg"), (".webp", "image/webp"))


def maps_dir(cfg: dict | None = None) -> Path:
    """Cartella delle mappe offline: ``map_maps_dir`` (default ``maps/`` nel progetto)."""
    from .gen import repo_root
    raw = str((cfg or {}).get("map_maps_dir") or DEFAULT_MAPS_DIR).strip() or DEFAULT_MAPS_DIR
    p = Path(os.path.expanduser(raw))
    return p if p.is_absolute() else (repo_root() / p)


def _is_xyz_dir(p: Path) -> bool:
    """True se ``p`` contiene tile ``{z}/{x}/{y}.<ext>`` (controllo rapido, si ferma al 1o)."""
    if not p.is_dir():
        return False
    try:
        for z in p.iterdir():
            if not (z.is_dir() and _ZOOM_DIR_RE.match(z.name)):
                continue
            for x in z.iterdir():
                if not (x.is_dir() and _ZOOM_DIR_RE.match(x.name)):
                    continue
                for y in x.iterdir():
                    if y.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                        return True
    except OSError:
        return False
    return False


class TileSource:
    """Sorgente di tile (base). ``tile()`` ritorna ``(bytes, content_type)`` o None."""

    kind = "?"

    def __init__(self, name: str, path: Path):
        self.name = str(name)
        self.path = Path(path)

    def exists(self) -> bool:
        return False

    def tile(self, z: int, x: int, y: int):
        raise NotImplementedError

    def info(self) -> dict:
        return {"name": self.name, "type": self.kind, "path": str(self.path),
                "available": bool(self.exists())}


class DirSource(TileSource):
    """Cartella slippy XYZ: ``{z}/{x}/{y}.png`` (o .jpg/.webp).

    Tollerante sullo **zero-padding** dei nomi: molte raccolte usano ``06/30/29.png``
    invece di ``6/30/29.png`` quindi si provano ``6``, ``06``, ``006`` e per i file si
    confronta il valore numerico dello stem.
    """

    kind = "dir"
    _CTYPE = {e: c for e, c in TILE_EXTS}

    @staticmethod
    def _name_candidates(n: int) -> tuple:
        return (str(n), f"{n:02d}", f"{n:03d}")

    def exists(self) -> bool:
        return _is_xyz_dir(self.path)

    def tile(self, z: int, x: int, y: int):
        z, x, y = int(z), int(x), int(y)
        for zname in self._name_candidates(z):
            zd = self.path / zname
            if not zd.is_dir():
                continue
            for xname in self._name_candidates(x):
                xd = zd / xname
                if not xd.is_dir():
                    continue
                try:
                    entries = list(xd.iterdir())
                except OSError:
                    return None
                for f in entries:
                    ext = f.suffix.lower()
                    if ext not in self._CTYPE:
                        continue
                    if f.stem.isdigit() and int(f.stem) == y:
                        try:
                            return f.read_bytes(), self._CTYPE[ext]
                        except OSError:
                            return None
        return None



class MBTilesSource(TileSource):
    """File ``.mbtiles`` (SQLite). La tabella ``tiles`` e' in **TMS** → flip Y."""

    kind = "mbtiles"

    def __init__(self, name: str, path: Path):
        super().__init__(name, path)
        self._md = None

    def _con(self):
        return sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=2.0)

    def exists(self) -> bool:
        if not self.path.is_file():
            return False
        try:
            with closing(self._con()) as c:
                c.execute("SELECT 1 FROM tiles LIMIT 1")
            return True
        except sqlite3.Error:
            return False

    def metadata(self) -> dict:
        if self._md is None:
            self._md = {}
            try:
                with closing(self._con()) as c:
                    for k, v in c.execute("SELECT name, value FROM metadata"):
                        self._md[str(k)] = v
            except sqlite3.Error:
                pass
        return self._md

    def content_type(self) -> str:
        fmt = str(self.metadata().get("format") or "png").lower()
        if fmt in ("jpg", "jpeg"):
            return "image/jpeg"
        if fmt == "webp":
            return "image/webp"
        return "image/png"

    def tile(self, z: int, x: int, y: int):
        z, x, y = int(z), int(x), int(y)
        tms_row = (1 << z) - 1 - y          # TMS (MBTiles) -> XYZ (Leaflet)
        try:
            with closing(self._con()) as c:
                row = c.execute(
                    "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? "
                    "AND tile_row=?", (z, x, tms_row)).fetchone()
        except sqlite3.Error:
            return None
        if not row or row[0] is None:
            return None
        return bytes(row[0]), self.content_type()

    def info(self) -> dict:
        d = super().info()
        md = self.metadata()
        d["format"] = md.get("format")
        d["bounds"] = md.get("bounds")
        d["description"] = md.get("description") or md.get("name")
        return d


# ---------------------------------------------------------------- layer discovery

def make_source(name: str, kind: str, path: Path):
    """Crea la sorgente giusta per ``kind`` (``dir`` / ``mbtiles`` / ``auto``)."""
    kind = str(kind or "auto").lower()
    p = Path(path)
    if kind == "mbtiles" or (kind == "auto" and p.suffix.lower() == ".mbtiles"):
        return MBTilesSource(name, p)
    if kind in ("dir", "auto"):
        return DirSource(name, p)
    return None


def layers(cfg: dict | None = None) -> list:
    """Layer offline disponibili.

    Se ``map_layers`` nel profilo e' una lista non vuota, usa quella; altrimenti
    **auto-scan** di ``maps_dir(cfg)``: ogni ``*.mbtiles`` e ogni sottocartella con
    tile ``{z}/{x}/{y}.png`` diventa un layer (nome = nome file/cartella).
    """
    cfg = cfg or {}
    conf = cfg.get("map_layers") or []
    out: list = []
    if isinstance(conf, list) and conf:
        for e in conf:
            if not isinstance(e, dict):
                continue
            raw = str(e.get("path") or "").strip()
            if not raw:
                continue
            path = Path(os.path.expanduser(raw))
            if not path.is_absolute():
                path = maps_dir(cfg) / path
            src = make_source(str(e.get("name") or path.stem), str(e.get("type") or "auto"), path)
            if src is not None:
                out.append(src)
        return out
    d = maps_dir(cfg)
    try:
        entries = sorted(d.iterdir())
    except OSError:
        return []
    for p in entries:
        if p.name.startswith("."):
            continue
        if p.is_file() and p.suffix.lower() == ".mbtiles":
            out.append(MBTilesSource(p.stem, p))
        elif p.is_dir() and _is_xyz_dir(p):
            out.append(DirSource(p.name, p))
    return out


def layer_by_name(cfg: dict, name: str):
    """Trova il layer per nome (case-insensitive); None se non esiste."""
    want = str(name or "").strip().lower()
    for src in layers(cfg):
        if src.name.lower() == want:
            return src
    return None


def get_tile(cfg: dict, name: str, z: int, x: int, y: int):
    """``(bytes, content_type)`` del tile richiesto, oppure None."""
    src = layer_by_name(cfg, name)
    if src is None:
        return None
    return src.tile(z, x, y)


def layers_info(cfg: dict) -> list:
    """Info (per ``/meta.json``) di tutti i layer offline."""
    out = []
    for src in layers(cfg):
        try:
            info = src.info()
        except Exception:  # noqa: BLE001
            info = {"name": src.name, "type": src.kind, "available": False}
        info["url"] = "/tiles/" + src.name + "/{z}/{x}/{y}.png"
        out.append(info)
    return out


# ---------------------------------------------------------------- bbox / download

def latlon_to_tile(lat: float, lon: float, z: int) -> tuple:
    """(x, y) XYZ del tile che contiene (lat, lon) al livello ``z``."""
    n = 2 ** int(z)
    x = int((float(lon) + 180.0) / 360.0 * n)
    lat_r = math.radians(max(-85.05112878, min(85.05112878, float(lat))))
    y = int((1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def parse_bbox(text: str):
    """``"W,S,E,N"`` (gradi decimali, lon/lat) → ``(west, south, east, north)`` o None."""
    try:
        parts = [float(x) for x in str(text or "").replace(";", ",").split(",")]
    except ValueError:
        return None
    if len(parts) != 4:
        return None
    w, s, e, n = parts
    if not (-180 <= w <= 180 and -180 <= e <= 180 and -85 <= s <= 85 and -85 <= n <= 85):
        return None
    return (min(w, e), min(s, n), max(w, e), max(s, n))


def parse_zooms(text: str) -> list:
    """``"8-12"`` / ``"10"`` / ``"8,10,12"`` → lista di zoom interi."""
    s = str(text or "").strip()
    out: list = []
    if "-" in s and "," not in s:
        a, _, b = s.partition("-")
        try:
            lo, hi = int(a), int(b)
        except ValueError:
            return []
        if lo > hi:
            lo, hi = hi, lo
        return list(range(max(0, lo), min(19, hi) + 1))
    for part in s.split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return [z for z in out if 0 <= z <= 19]


def tiles_for_bbox(west: float, south: float, east: float, north: float, zoom: int):
    """Genera ``(z, x, y)`` XYZ che coprono il bbox al livello ``zoom``."""
    n = 2 ** int(zoom)
    x0, y0 = latlon_to_tile(north, west, zoom)
    x1, y1 = latlon_to_tile(south, east, zoom)
    for x in range(min(x0, x1), max(x0, x1) + 1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            if 0 <= x < n and 0 <= y < n:
                yield int(zoom), x, y


TILE_URLS = {
    "osm": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "topo": "https://tile.opentopomap.org/{z}/{x}/{y}.png",
}
NOTE = {
    "osm": "OpenStreetMap: © OpenStreetMap contributors (ODbL) — uso personale, no bulk",
    "topo": "OpenTopoMap: © OpenStreetMap contributors, SRTM | © OpenTopoMap (CC-BY-SA) — "
            "uso personale, no download massivi",
}


def user_agent() -> str:
    """User-Agent educato per i server di tile (richiesto dalle policy OSM)."""
    try:
        from .. import __version__
        ver = __version__
    except Exception:  # noqa: BLE001
        ver = "0"
    return f"packetradio-control/{ver} (offline map tiles; personal use)"


def download(cfg: dict, bbox_text: str, zooms_text: str = "8-12", source: str = "topo",
             out: str | None = None, throttle: float = 0.2, timeout: float = 15.0,
             progress=None, max_tiles: int = 20000) -> dict:
    """Scarica i tile di ``source`` (``osm`` | ``topo``) in una cartella XYZ.

    Salva in ``maps_dir(cfg)/<source>`` (oppure ``out``); i tile gia' presenti sono
    saltati (riprendibile). Ritorna ``{ok, dir, downloaded, skipped, failed, total, detail}``.
    """
    import urllib.request
    src = str(source or "topo").strip().lower()
    if src not in TILE_URLS:
        return {"ok": False, "detail": f"sorgente sconosciuta: {source} "
                                       f"(usa: {', '.join(TILE_URLS)})"}
    bbox = parse_bbox(bbox_text)
    if not bbox:
        return {"ok": False, "detail": 'bbox non valido: usa "W,S,E,N" in gradi decimali '
                                       "(es. 11.5,44.5,13.5,46.5)"}
    zooms = parse_zooms(zooms_text) if str(zooms_text or "").strip() else [8, 9, 10, 11, 12]
    if not zooms:
        return {"ok": False, "detail": "zoom non validi: usa es. 8-12 oppure 10,12"}
    dest = Path(os.path.expanduser(out)) if out else (maps_dir(cfg) / src)
    if not dest.is_absolute():
        dest = maps_dir(cfg) / dest
    w, s, e, n = bbox
    jobs: list = []
    for z in zooms:
        jobs.extend(tiles_for_bbox(w, s, e, n, z))
    if not jobs:
        return {"ok": False, "detail": "nessun tile per questo bbox/zoom"}
    if len(jobs) > int(max_tiles):
        return {"ok": False, "detail": f"troppi tile ({len(jobs)} > {max_tiles}): riduci "
                                       "bbox/zoom oppure alza --max-tiles"}
    dl = skip = fail = 0
    ua = user_agent()
    for (z, x, y) in jobs:
        f = dest / str(z) / str(x) / f"{y}.png"
        try:
            if f.is_file() and f.stat().st_size > 0:
                skip += 1
                continue
        except OSError:
            pass
        url = TILE_URLS[src].format(z=z, x=x, y=y)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            dl += 1
        except Exception as e:  # noqa: BLE001
            fail += 1
            if callable(progress):
                progress(f"FAIL {z}/{x}/{y}: {e}")
        if throttle and float(throttle) > 0:
            time.sleep(float(throttle))
    detail = f"{dl} scaricati, {skip} gia' presenti, {fail} falliti -> {dest}"
    if src in NOTE:
        detail += " | " + NOTE[src]
    return {"ok": (fail == 0 or dl > 0), "dir": str(dest), "downloaded": dl,
            "skipped": skip, "failed": fail, "total": len(jobs), "detail": detail}
