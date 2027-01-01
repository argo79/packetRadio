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
import shutil
import sqlite3
import tempfile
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
                "model": "raster",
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
    """File ``.mbtiles`` (SQLite): tile **raster** (png/jpg) o **vettoriali** (pbf).

    La tabella ``tiles`` è in convenzione **TMS** (spec MBTiles) → flip Y; alcuni
    generatori (es. tilemaker) scrivono invece in **XYZ**: ``y_scheme`` = ``tms`` |
    ``xyz`` | ``auto`` (default: rilevato dal ``bounds`` del file).
    """

    kind = "mbtiles"

    def __init__(self, name: str, path: Path, y_scheme: str = "auto"):
        super().__init__(name, path)
        self._md = None
        self._detected = None
        self.y_scheme = str(y_scheme or "auto").lower()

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

    def format(self) -> str:
        return str(self.metadata().get("format") or "png").lower()

    def is_vector(self) -> bool:
        return self.format() in ("pbf", "mvt")

    def content_type(self) -> str:
        fmt = self.format()
        if fmt in ("pbf", "mvt"):
            return "application/vnd.mapbox-vector-tile"
        if fmt in ("jpg", "jpeg"):
            return "image/jpeg"
        if fmt == "webp":
            return "image/webp"
        return "image/png"

    def scheme(self) -> str:
        """'tms' (spec) o 'xyz': override esplicito oppure rilevato dai dati."""
        if self.y_scheme in ("tms", "xyz"):
            return self.y_scheme
        if self._detected is None:
            self._detected = self._detect_scheme()
        return self._detected

    def _detect_scheme(self) -> str:
        """Prova col centro dei `bounds`: la riga che esiste indica la convenzione."""
        md = self.metadata()
        try:
            zmin = int(md.get("minzoom") or 0)
            zmax = int(md.get("maxzoom") or zmin)
            w, s, e, n = [float(x) for x in str(md.get("bounds", "")).split(",")]
        except (TypeError, ValueError):
            return "tms"
        z = min(max(max(zmin, 4), zmin), zmax)
        x, y = latlon_to_tile((s + n) / 2.0, (w + e) / 2.0, z)
        try:
            with closing(self._con()) as c:
                rows = {int(r[0]) for r in c.execute(
                    "SELECT tile_row FROM tiles WHERE zoom_level=? AND tile_column=?", (z, x))}
        except sqlite3.Error:
            return "tms"
        tms = (1 << z) - 1 - y
        if y in rows and tms not in rows:
            return "xyz"
        return "tms"

    def tile(self, z: int, x: int, y: int):
        z, x, y = int(z), int(x), int(y)
        row_idx = y if self.scheme() == "xyz" else ((1 << z) - 1 - y)
        try:
            with closing(self._con()) as c:
                row = c.execute(
                    "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? "
                    "AND tile_row=?", (z, x, row_idx)).fetchone()
        except sqlite3.Error:
            return None
        if not row or row[0] is None:
            return None
        return bytes(row[0]), self.content_type()

    def info(self) -> dict:
        d = super().info()
        md = self.metadata()
        d["format"] = md.get("format")
        d["vector"] = self.is_vector()
        d["y_scheme"] = self.scheme()
        d["bounds"] = md.get("bounds")
        for k in ("minzoom", "maxzoom"):
            try:
                d[k] = int(md[k])
            except (KeyError, TypeError, ValueError):
                pass
        d["description"] = md.get("description") or md.get("name")
        return d



# ---------------------------------------------------------------- layer discovery

def make_source(name: str, kind: str, path: Path, y_scheme: str = "auto"):
    """Crea la sorgente giusta per ``kind`` (``dir`` / ``mbtiles`` / ``auto``)."""
    kind = str(kind or "auto").lower()
    p = Path(path)
    if kind == "mbtiles" or (kind == "auto" and p.suffix.lower() == ".mbtiles"):
        return MBTilesSource(name, p, y_scheme=y_scheme)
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
            src = make_source(str(e.get("name") or path.stem), str(e.get("type") or "auto"), path,
                              y_scheme=str(e.get("y_scheme") or "auto"))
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
        info.setdefault("vector", False)
        ext = "pbf" if info.get("vector") else "png"
        info["url"] = "/tiles/" + src.name + "/{z}/{x}/{y}." + ext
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


# --------------------------------------------------- import / conversione mappe utente

TILEMAKER_ASSETS = (
    ("/usr/share/doc/tilemaker/examples/config-openmaptiles.json",
     "/usr/share/doc/tilemaker/examples/process-openmaptiles.lua"),
    ("/usr/share/tilemaker/resources/config-openmaptiles.json",
     "/usr/share/tilemaker/resources/process-openmaptiles.lua"),
    ("/usr/local/share/tilemaker/resources/config-openmaptiles.json",
     "/usr/local/share/tilemaker/resources/process-openmaptiles.lua"),
)


def tilemaker_exe():
    """Percorso di ``tilemaker`` (PATH o ~/.local/bin) oppure None."""
    e = shutil.which("tilemaker")
    if e:
        return e
    local = Path.home() / ".local" / "bin" / "tilemaker"
    return str(local) if local.is_file() and os.access(local, os.X_OK) else None


def tilemaker_assets(config=None, process=None):
    """(config.json, process.lua) del profilo OpenMapTiles per tilemaker, o (None, None)."""
    if config and process:
        return str(config), str(process)
    for c, p in TILEMAKER_ASSETS:
        if Path(c).is_file() and Path(p).is_file():
            return (str(config) if config else c), (str(process) if process else p)
    return None, None


def default_layer_name(path) -> str:
    """Nome layer dall'input: ``italy-261231.osm.pbf`` → ``italy-261231``."""
    n = Path(path).name
    low = n.lower()
    for suf in (".osm.pbf", ".pbf", ".mbtiles"):
        if low.endswith(suf):
            return n[: -len(suf)]
    return Path(path).stem


def pbf_bbox(path):
    """``minlon,minlat,maxlon,maxlat`` del PBF via ``osmium fileinfo`` (header o dati).

    Serve a tilemaker quando il file non ha il bbox nell'header (es. estratti fatti
    con ``osmium extract``). Ritorna None se osmium non c'e' o non trova nulla.
    """
    import subprocess
    exe = shutil.which("osmium")
    if not exe:
        return None
    for key in ("header.boxes", "data.bbox"):
        try:
            out = subprocess.run([exe, "fileinfo", "-e", "-g", key, str(path)],
                                 capture_output=True, text=True, timeout=600).stdout or ""
        except Exception:  # noqa: BLE001
            continue
        m = re.search(r"\(([-0-9.eE]+),([-0-9.eE]+),([-0-9.eE]+),([-0-9.eE]+)\)", out)
        if m:
            return ",".join(m.groups())
    return None


def convert_pbf(cfg: dict, pbf_path, name: str | None = None, config=None, process=None,
                store: bool = True, threads: int | None = None, timeout: float | None = None,
                bbox: str | None = None, progress=None, log_path=None) -> dict:
    """Converte un ``.osm.pbf`` in ``maps/<name>.mbtiles`` **vettoriale** con tilemaker.

    ``store=True`` usa ``--store`` su disco (poca RAM, utile per estrazioni grandi);
    ``log_path`` scrive l'output di tilemaker su file (per conversioni lunghe);
    ``bbox`` = ``minlon,minlat,maxlon,maxlat`` (auto da ``osmium`` se manca nell'header).
    """
    import subprocess
    src = Path(os.path.expanduser(str(pbf_path)))
    if not src.is_file():
        return {"ok": False, "detail": f"file non trovato: {src}"}
    if src.suffix.lower() != ".pbf":
        return {"ok": False, "detail": f"non e' un .pbf: {src.name}"}
    exe = tilemaker_exe()
    if not exe:
        return {"ok": False, "detail": "tilemaker non installato — esegui: "
                                       "sudo apt install tilemaker"}
    cpath, ppath = tilemaker_assets(config, process)
    if not cpath or not ppath:
        return {"ok": False, "detail": "config/process tilemaker non trovati: serve "
                                       "config-openmaptiles.json + process-openmaptiles.lua"}
    dest_dir = maps_dir(cfg)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"{name or default_layer_name(src)}.mbtiles"
    args = [exe, "--input", str(src), "--output", str(out),
            "--config", str(cpath), "--process", str(ppath)]
    bb = bbox or pbf_bbox(src)
    if bb:
        args += ["--bbox", str(bb)]
    if threads:
        args += ["--threads", str(int(threads))]
    tmp_store = None
    if store:
        tmp_store = Path(tempfile.gettempdir()) / f"tilemaker-store-{os.getpid()}-{int(time.time())}"
        args += ["--store", str(tmp_store)]
    if callable(progress):
        progress(f"tilemaker: {src.name} -> {out} (store su disco: {'si' if store else 'no'})"
                 + (f" | log: {log_path}" if log_path else ""))
    rc, txt = 1, ""
    try:
        if log_path:
            lp = Path(log_path)
            lp.parent.mkdir(parents=True, exist_ok=True)
            with open(lp, "wb") as lf:
                rc = subprocess.run(args, stdout=lf, stderr=subprocess.STDOUT,
                                    timeout=timeout).returncode
        else:
            p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            rc, txt = p.returncode, ((p.stderr or "") + (p.stdout or ""))
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": f"tilemaker: timeout ({timeout}s)"}
    except OSError as e:
        return {"ok": False, "detail": f"tilemaker: {e}"}
    finally:
        if tmp_store:
            shutil.rmtree(tmp_store, ignore_errors=True)
    if rc != 0 or not out.is_file():
        tail = (txt or "").strip()[-300:]
        return {"ok": False, "detail": f"tilemaker rc={rc}: {tail}".strip()}
    mb = out.stat().st_size / 1e6
    return {"ok": True, "path": str(out), "name": out.stem, "kind": "mbtiles",
            "detail": f"MBTiles vettoriale creato: {out} ({mb:.0f} MB)"}


def import_map(cfg: dict, src_path, name: str | None = None, progress=None,
               log_path=None, bbox: str | None = None) -> dict:
    """Importa una mappa utente in ``maps/``.

    - ``*.osm.pbf`` / ``*.pbf`` → ``convert_pbf`` (tilemaker → MBTiles vettoriale);
    - ``*.mbtiles`` (raster o vettoriale) → copia in ``maps/``;
    - cartella con tile ``{z}/{x}/{y}.png`` → copia in ``maps/<nome>/``.
    """
    src = Path(os.path.expanduser(str(src_path)))
    if not src.exists():
        return {"ok": False, "detail": f"non trovato: {src}"}
    dest_dir = maps_dir(cfg)
    low = src.name.lower()
    if src.is_file() and low.endswith(".mbtiles"):
        nm = name or src.stem
        dest = dest_dir / f"{nm}.mbtiles"
        if dest.exists() and dest.resolve() != src.resolve():
            return {"ok": False, "detail": f"esiste gia': {dest} (usa un altro nome)"}
        dest_dir.mkdir(parents=True, exist_ok=True)
        if dest.resolve() != src.resolve():
            shutil.copy2(src, dest)
        return {"ok": True, "kind": "mbtiles", "path": str(dest), "name": nm,
                "detail": f"mappa importata: {dest}"}
    if src.is_file() and low.endswith(".pbf"):
        return convert_pbf(cfg, src, name=name or default_layer_name(src),
                           bbox=bbox, progress=progress, log_path=log_path)
    if src.is_dir():
        if not _is_xyz_dir(src):
            return {"ok": False, "detail": "cartella senza tile {z}/{x}/{y}.png"}
        nm = name or src.name
        dest = dest_dir / nm
        if dest.exists() and dest.resolve() != src.resolve():
            return {"ok": False, "detail": f"esiste gia': {dest} (usa un altro nome)"}
        dest_dir.mkdir(parents=True, exist_ok=True)
        if dest.resolve() != src.resolve():
            shutil.copytree(src, dest)
        return {"ok": True, "kind": "dir", "path": str(dest), "name": nm,
                "detail": f"mappa importata: {dest}"}
    return {"ok": False, "detail": f"formato non supportato: {src.name} "
                                   "(usa .osm.pbf, .mbtiles o una cartella di tile)"}
