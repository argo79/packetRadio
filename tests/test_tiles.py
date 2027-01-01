"""Test di core/tiles.py: sorgenti offline (cartella XYZ + MBTiles), auto-scan, download."""
import sqlite3
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from packetradio.core import tiles


def _make_mbtiles(path: Path, rows, fmt="png"):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE metadata (name text, value text)")
    c.execute("CREATE TABLE tiles (zoom_level integer, tile_column integer, "
              "tile_row integer, tile_data blob)")
    c.executemany("INSERT INTO metadata VALUES (?,?)",
                  [("name", "test"), ("format", fmt), ("bounds", "0,0,1,1")])
    c.executemany("INSERT INTO tiles VALUES (?,?,?,?)", rows)
    c.commit()
    c.close()


class TestTileSources(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = {"map_maps_dir": str(self.root), "map_layers": []}

    def tearDown(self):
        self.tmp.cleanup()

    def test_dir_source_zero_padding(self):
        d = self.root / "OSMTiles"
        (d / "06" / "30").mkdir(parents=True)
        (d / "06" / "30" / "29.png").write_bytes(b"PNGDATA")
        src = tiles.DirSource("OSMTiles", d)
        self.assertTrue(src.exists())
        self.assertEqual(src.tile(6, 30, 29), (b"PNGDATA", "image/png"))
        self.assertIsNone(src.tile(6, 30, 28))        # tile mancante
        self.assertIsNone(src.tile(9, 1, 1))          # zoom assente

    def test_mbtiles_flip_y(self):
        p = self.root / "adria.mbtiles"
        # XYZ (z=2, x=1, y=1) -> TMS row = (1<<2)-1-1 = 2
        _make_mbtiles(p, [(2, 1, 2, b"TILE-Y1"), (2, 1, 1, b"TILE-Y2")])
        src = tiles.MBTilesSource("adria", p)
        self.assertTrue(src.exists())
        self.assertEqual(src.tile(2, 1, 1), (b"TILE-Y1", "image/png"))
        self.assertEqual(src.tile(2, 1, 2), (b"TILE-Y2", "image/png"))
        self.assertIsNone(src.tile(2, 0, 0))
        self.assertEqual(src.info()["format"], "png")

    def test_mbtiles_jpeg_content_type(self):
        p = self.root / "jpeg.mbtiles"
        _make_mbtiles(p, [(1, 0, 0, b"JFIF")], fmt="jpg")
        src = tiles.MBTilesSource("jpeg", p)
        self.assertEqual(src.tile(1, 0, 1), (b"JFIF", "image/jpeg"))

    def test_mbtiles_non_valido(self):
        p = self.root / "rotto.mbtiles"
        p.write_bytes(b"non sono un db sqlite")
        src = tiles.MBTilesSource("rotto", p)
        self.assertFalse(src.exists())
        self.assertIsNone(src.tile(1, 0, 0))

    def test_auto_scan(self):
        (self.root / "layerA" / "6" / "1").mkdir(parents=True)
        (self.root / "layerA" / "6" / "1" / "1.png").write_bytes(b"x")
        _make_mbtiles(self.root / "maps.mbtiles", [(1, 0, 0, b"y")])
        (self.root / "vuota").mkdir()                 # cartella senza tile: ignorata
        (self.root / "note.txt").write_text("no")
        names = [(s.name, s.kind) for s in tiles.layers(self.cfg)]
        self.assertEqual(names, [("layerA", "dir"), ("maps", "mbtiles")])
        self.assertIsNotNone(tiles.get_tile(self.cfg, "layerA", 6, 1, 1))
        self.assertIsNone(tiles.get_tile(self.cfg, "nessuno", 6, 1, 1))
        info = tiles.layers_info(self.cfg)
        self.assertTrue(all(i["available"] for i in info))
        self.assertEqual(info[0]["url"], "/tiles/layerA/{z}/{x}/{y}.png")

    def test_map_layers_espliciti(self):
        (self.root / "sub" / "1" / "0").mkdir(parents=True)
        (self.root / "sub" / "1" / "0" / "0.png").write_bytes(b"z")
        cfg = {"map_maps_dir": str(self.root),
               "map_layers": [{"name": "Mia", "type": "dir", "path": "sub"},
                              {"name": "rotta", "type": "boh", "path": "sub"},
                              {"name": "vuota", "type": "dir", "path": ""}]}
        ls = tiles.layers(cfg)
        self.assertEqual([s.name for s in ls], ["Mia"])
        self.assertEqual(tiles.get_tile(cfg, "mia", 1, 0, 0), (b"z", "image/png"))


class TestBboxAndDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = {"map_maps_dir": str(self.root)}

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_bbox(self):
        self.assertEqual(tiles.parse_bbox("12.5,45.9,11.5,45.5"), (11.5, 45.5, 12.5, 45.9))
        self.assertIsNone(tiles.parse_bbox("1,2,3"))
        self.assertIsNone(tiles.parse_bbox("a,b,c,d"))
        self.assertIsNone(tiles.parse_bbox("0,95,1,96"))

    def test_parse_zooms(self):
        self.assertEqual(tiles.parse_zooms("8-10"), [8, 9, 10])
        self.assertEqual(tiles.parse_zooms("10-8"), [8, 9, 10])
        self.assertEqual(tiles.parse_zooms("7, 9"), [7, 9])
        self.assertEqual(tiles.parse_zooms("boh"), [])

    def test_latlon_to_tile_e_bbox(self):
        x, y = tiles.latlon_to_tile(45.6042, 12.2083, 6)   # JN65CO
        self.assertEqual((x, y), (34, 22))
        got = list(tiles.tiles_for_bbox(12.15, 45.61, 12.20, 45.62, 12))
        self.assertEqual(got, [(12, 2186, 1463)])          # bbox dentro un solo tile

    def test_download_scrive_e_salta_esistenti(self):
        calls = []

        class _Resp:
            def read(self):
                return b"IMG"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            calls.append(req.full_url)
            return _Resp()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            r = tiles.download(self.cfg, "12.15,45.61,12.20,45.62", "12", source="topo",
                               throttle=0)
            self.assertTrue(r["ok"], r["detail"])
            self.assertEqual(r["downloaded"], 1)
            f = Path(r["dir"]) / "12" / "2186" / "1463.png"
            self.assertTrue(f.is_file())
            self.assertTrue(calls[0].startswith("https://tile.opentopomap.org/12/"))
            r2 = tiles.download(self.cfg, "12.15,45.61,12.20,45.62", "12", source="topo",
                                throttle=0)
            self.assertEqual((r2["downloaded"], r2["skipped"]), (0, 1))
            self.assertEqual(len(calls), 1)            # nessuna nuova richiesta
        self.assertEqual(Path(r["dir"]), self.root / "topo")
        self.assertIn("OpenTopoMap", r["detail"])

    def test_download_parametri_non_validi(self):
        self.assertFalse(tiles.download(self.cfg, "x", "12")["ok"])
        self.assertFalse(tiles.download(self.cfg, "12,45,13,46", "12", source="nope")["ok"])
        r = tiles.download(self.cfg, "12,45,13,46", "12", max_tiles=1)
        self.assertFalse(r["ok"])
        self.assertIn("troppi tile", r["detail"])

    def test_download_rete_assente(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=urllib.error.URLError("offline")):
            r = tiles.download(self.cfg, "12.15,45.61,12.20,45.62", "12", throttle=0)
        self.assertFalse(r["ok"])
        self.assertEqual(r["failed"], 1)
