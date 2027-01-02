"""Test di core/mapserver.py (payload mappa, tile offline, Leaflet locale) + auto-collect."""
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from packetradio.core import aprs_ingest, config as C, mapserver

_TMP_MAPS = tempfile.mkdtemp(prefix="pr-maps-")   # mappe isolate: niente cartella reale
CFG = C.deep_merge(C.DEFAULTS, {"identity": {"callsign": "IU3IOK", "ssid": 0,
                                             "locator": "JN65CO"},
                                "map_maps_dir": _TMP_MAPS})


class TestMapPayload(unittest.TestCase):
    def setUp(self):
        # isola dagli aircraft.json reali di readsb (potrebbero esistere in /tmp o /run)
        self._adsb_patch = mock.patch.object(mapserver, "_adsb_positions", return_value=[])
        self._adsb_patch.start()
        self.addCleanup(self._adsb_patch.stop)
        aprs_ingest.STATIONS.clear()
        aprs_ingest.STATIONS.update({
            "IU3XYZ-1": {"call": "IU3XYZ-1", "lat": 45.605, "lon": 12.243,
                         "comment": "vicino", "source": "LoRa", "ts": 100.0},
            "IK0FAR": {"call": "IK0FAR", "lat": 45.4642, "lon": 9.19,
                       "comment": "lontano", "source": "RF", "ts": 200.0},
        })

    def tearDown(self):
        aprs_ingest.STATIONS.clear()

    def test_positions_payload_ordina_per_distanza(self):
        with mock.patch.object(mapserver.positions, "snapshot", return_value=[]):
            data = mapserver.positions_payload(CFG)
        self.assertEqual([d["call"] for d in data], ["IU3XYZ-1", "IK0FAR"])
        first = data[0]
        self.assertAlmostEqual(first["km"], 2.7, places=1)
        self.assertEqual(first["card"], "E")
        self.assertEqual(first["source"], "LoRa")
        self.assertGreater(data[1]["km"], 100)

    def test_positions_payload_senza_locator(self):
        cfg = C.deep_merge(C.DEFAULTS, {"identity": {"callsign": "IU3IOK"}})
        with mock.patch.object(mapserver.positions, "snapshot", return_value=[]):
            data = mapserver.positions_payload(cfg)
        self.assertTrue(all(d["km"] is None for d in data))

    def test_positions_payload_dedup_per_ts(self):
        with mock.patch.object(mapserver.positions, "snapshot", return_value=[
                {"call": "IU3XYZ-1", "lat": 45.0, "lon": 12.0, "source": "direwolf",
                 "ts": 50.0}]):
            data = mapserver.positions_payload(CFG)
        row = [d for d in data if d["call"] == "IU3XYZ-1"][0]
        self.assertEqual(row["source"], "LoRa")     # ts 100 > 50
        self.assertAlmostEqual(row["lat"], 45.605, places=3)

    def test_meta_payload(self):
        meta = mapserver.meta_payload(CFG)
        self.assertIsNotNone(meta["home"])
        self.assertEqual(meta["home"]["locator"], "JN65CO")
        self.assertAlmostEqual(meta["home"]["lat"], 45.6042, places=3)
        self.assertEqual(meta["home"]["call"], "IU3IOK")
        self.assertIn("running", meta["auto"])


class TestMapHttp(unittest.TestCase):
    def test_endpoints(self):
        srv = mapserver.serve(CFG, 0)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with mock.patch.object(mapserver.positions, "snapshot", return_value=[]):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/positions.json",
                                            timeout=8) as r:
                    self.assertEqual(r.status, 200)
                    json.loads(r.read().decode())
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/meta.json", timeout=8) as r:
                meta = json.loads(r.read().decode())
                self.assertEqual(meta["home"]["locator"], "JN65CO")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=8) as r:
                html = r.read().decode()
                self.assertIn("packetRadio MAP", html)
                self.assertIn("/meta.json", html)
        finally:
            srv.shutdown()
            srv.server_close()


class TestMapOffline(unittest.TestCase):
    """Tile offline (cartella XYZ) serviti dal mapserver + Leaflet locale + /meta.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        d = self.root / "OSMTiles"
        (d / "06" / "30").mkdir(parents=True)
        (d / "06" / "30" / "29.png").write_bytes(b"PNGDATA")
        self.cfg = C.deep_merge(C.DEFAULTS, {"map_maps_dir": str(self.root)})
        self.srv = mapserver.serve(self.cfg, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=8) as r:
                return r.status, r.headers.get("Content-Type"), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type"), e.read()

    def test_tile_offline(self):
        st, ct, body = self._get("/tiles/OSMTiles/6/30/29.png")
        self.assertEqual(st, 200)
        self.assertEqual(ct, "image/png")
        self.assertEqual(body, b"PNGDATA")
        st, _, _ = self._get("/tiles/OSMTiles/6/30/28.png")     # tile mancante
        self.assertEqual(st, 404)
        st, _, _ = self._get("/tiles/NonEsiste/1/0/0.png")      # layer sconosciuto
        self.assertEqual(st, 404)

    def test_leaflet_locale(self):
        st, ct, body = self._get("/leaflet.js")
        self.assertEqual(st, 200)
        self.assertIn("javascript", ct)
        self.assertGreater(len(body), 50000)
        st, ct, body = self._get("/leaflet.css")
        self.assertEqual(st, 200)
        self.assertIn("text/css", ct)
        st, _, html = self._get("/")
        self.assertIn(b'"/leaflet.js"', html)
        self.assertNotIn(b"unpkg.com", html)                    # niente CDN

    def test_meta_layers_e_base_offline(self):
        st, _, body = self._get("/meta.json")
        self.assertEqual(st, 200)
        meta = json.loads(body)
        self.assertEqual(meta["base"], "offline")
        names = [l["name"] for l in meta["layers"]]
        self.assertIn("OSMTiles", names)
        self.assertIn("online_fallback", meta)
        self.assertIn("topomap", meta)

    def _add_pbf_mbtiles(self):
        import sqlite3
        p = self.root / "vec.mbtiles"
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE metadata (name text, value text)")
        c.execute("CREATE TABLE tiles (zoom_level integer, tile_column integer, "
                  "tile_row integer, tile_data blob)")
        c.executemany("INSERT INTO metadata VALUES (?,?)",
                      [("format", "pbf"), ("bounds", "0,0,1,1"),
                       ("minzoom", "2"), ("maxzoom", "2")])
        c.execute("INSERT INTO tiles VALUES (?,?,?,?)", (2, 1, 2, b"PBFBYTES"))
        c.commit()
        c.close()
        return p

    def test_tile_pbf_e_meta_vector(self):
        self._add_pbf_mbtiles()
        st, ct, body = self._get("/tiles/vec/2/1/1.pbf")
        self.assertEqual(st, 200)
        self.assertIn("mapbox-vector-tile", ct)
        self.assertEqual(body, b"PBFBYTES")
        st, _, raw = self._get("/meta.json")
        meta = json.loads(raw)
        vec = [l for l in meta["layers"] if l["name"] == "vec"][0]
        self.assertTrue(vec["vector"])
        self.assertEqual(vec["url"], "/tiles/vec/{z}/{x}/{y}.pbf")

    def test_vectorgrid_static(self):
        st, ct, body = self._get("/leaflet.vectorgrid.js")
        self.assertEqual(st, 200)
        self.assertIn("javascript", ct)
        self.assertGreater(len(body), 20000)

    def test_meta_base_online_senza_layer(self):
        with tempfile.TemporaryDirectory() as empty:
            cfg = C.deep_merge(C.DEFAULTS, {"map_maps_dir": empty})
            meta = mapserver.meta_payload(cfg)
        self.assertEqual(meta["base"], "online")
        self.assertEqual(meta["layers"], [])


class TestAutoCollect(unittest.TestCase):
    def tearDown(self):
        aprs_ingest.stop_auto()
        aprs_ingest.STATIONS.clear()

    def test_start_stop_auto(self):
        calls = {"n": 0}

        def fake_collect(cfg, kiss_seconds=1.5):
            calls["n"] += 1
            return aprs_ingest.STATIONS

        with mock.patch.object(aprs_ingest, "collect", fake_collect):
            self.assertFalse(aprs_ingest.auto_status()["running"])
            r = aprs_ingest.start_auto(CFG, interval=1)
            self.assertTrue(r["ok"])
            self.assertIn("avviato", r["detail"])
            self.assertTrue(aprs_ingest.auto_status()["running"])
            r2 = aprs_ingest.start_auto(CFG, interval=1)      # idempotente
            self.assertIn("gia' attivo", r2["detail"])
            time.sleep(0.4)
            self.assertGreaterEqual(calls["n"], 1)
            self.assertGreaterEqual(aprs_ingest.auto_status()["ticks"], 1)
            aprs_ingest.stop_auto()
            self.assertFalse(aprs_ingest.auto_status()["running"])
            self.assertIn("fermato", aprs_ingest.stop_auto()["detail"])


class TestAggregazioneAdsb(unittest.TestCase):
    """La mappa aggrega gli aerei ADS-B dai JSON di readsb (locale + online)."""

    def test_aerei_adsb_locale_e_online(self):
        with tempfile.TemporaryDirectory() as d:
            p1 = Path(d) / "loc.json"
            p2 = Path(d) / "rem.json"
            p1.write_text(json.dumps({"aircraft": [
                {"hex": "3c6444", "flight": "DLH123 ", "lat": 45.5, "lon": 9.2,
                 "alt_baro": 35000, "gs": 450.0, "track": 91.2, "seen": 1.0}]}))
            p2.write_text(json.dumps({"aircraft": [
                {"hex": "a1b2c3", "flight": "RYR456", "lat": 41.9, "lon": 12.5,
                 "alt_baro": "ground", "seen": 2.0},
                {"hex": "ffffff", "flight": "NOPOS"}]}))    # senza posizione: scartato
            rows = mapserver._adsb_positions(sources=[("ADS-B locale", str(p1)),
                                                      ("ADS-B online", str(p2))])
        bys = {r["call"]: r for r in rows}
        self.assertIn("DLH123", bys)
        self.assertEqual(bys["DLH123"]["source"], "ADS-B locale")
        self.assertIn("35000ft", bys["DLH123"]["comment"])
        self.assertIn("RYR456", bys)
        self.assertEqual(bys["RYR456"]["source"], "ADS-B online")
        self.assertIn("a terra", bys["RYR456"]["comment"])
        self.assertNotIn("NOPOS", bys)


if __name__ == "__main__":
    unittest.main()
