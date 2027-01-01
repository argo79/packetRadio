"""Test di core/mapserver.py (payload mappa) e auto-collect di core/aprs_ingest.py."""
import json
import threading
import time
import unittest
import urllib.request
from unittest import mock

from packetradio.core import aprs_ingest, config as C, mapserver

CFG = C.deep_merge(C.DEFAULTS, {"identity": {"callsign": "IU3IOK", "ssid": 0,
                                             "locator": "JN65CO"}})


class TestMapPayload(unittest.TestCase):
    def setUp(self):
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


if __name__ == "__main__":
    unittest.main()
