"""Test di core/network.py: identificazione porte (KISS/AGWPE/SDR), net_all, cache scan."""
import unittest
from unittest import mock

from packetradio.core import network


class TestIdentify(unittest.TestCase):
    def test_kiss_e_agwpe(self):
        self.assertEqual(network.identify([8000, 8001]), "direwolf")
        self.assertEqual(network.identify([8001, 80]), "lora-aprs")
        self.assertEqual(network.identify([8001]), "kiss-tnc")
        self.assertEqual(network.identify([8000]), "agwpe")

    def test_sdr_adsb_etc(self):
        self.assertEqual(network.identify([1234]), "rtl-tcp")          # rtl_tcp
        self.assertEqual(network.identify([1234, 80]), "rtl-tcp")
        self.assertEqual(network.identify([5555]), "spyserver")
        self.assertEqual(network.identify([30003]), "adsb")
        self.assertEqual(network.identify([30005, 80]), "adsb")
        self.assertEqual(network.identify([7633]), "rnode-wifi")
        self.assertEqual(network.identify([4242]), "reticulum-tcp")
        self.assertEqual(network.identify([80, 8080]), "unknown")
        self.assertEqual(network.identify([]), "unknown")

    def test_etichette_porte(self):
        self.assertEqual(network.port_label(8001), "KISS")
        self.assertEqual(network.port_label(8000), "AGWPE")
        self.assertEqual(network.port_label(1234), "SDR-rtl_tcp")
        self.assertEqual(network.port_label(30005), "ADS-B-Beast")
        self.assertEqual(network.port_label(9999), "?")


class TestScanHost(unittest.TestCase):
    def _scan(self, open_ports):
        with mock.patch.object(network, "tcp_open",
                               side_effect=lambda h, p, timeout=0.4: int(p) in open_ports):
            return network.scan_host("192.168.1.50")

    def test_sdr_in_ascolto(self):
        r = self._scan({1234})
        self.assertEqual(r["type"], "rtl-tcp")
        self.assertEqual(r["ports"], [1234])

    def test_agwpe_kiss(self):
        r = self._scan({8000, 8001})
        self.assertEqual(r["type"], "direwolf")
        self.assertEqual(sorted(r["ports"]), [8000, 8001])

    def test_kiss_generico_senza_web(self):
        r = self._scan({8001})
        self.assertEqual(r["type"], "kiss-tnc")
        self.assertIsNone(r["web_port"])

    def test_nessuna_porta(self):
        self.assertIsNone(self._scan(set()))

    def test_solo_web_ignorato(self):
        """Host con solo la porta web (80/8080) non è un'interfaccia radio: ignorato."""
        self.assertIsNone(self._scan({80}))
        self.assertIsNone(self._scan({80, 8080}))

    def test_tutte_le_porte_scansionate(self):
        for p in (8000, 8001, 1234, 5555, 7633, 4242, 30003, 30005):
            self.assertIn(p, network.SCAN_PORTS)


class TestNetAll(unittest.TestCase):
    CFG = {"devices": [{"name": "LoRa APRS", "type": "lora-aprs",
                        "host": "192.168.1.186", "port": 8001, "web_port": 80}]}

    def test_unione_configurati_e_rilevati(self):
        probe = [{"name": "LoRa APRS", "type": "lora-aprs", "host": "192.168.1.186",
                  "ping": True, "ports": {8001: True, 80: False}}]
        scan = [{"host": "192.168.1.186", "ports": [80, 8001], "type": "lora-aprs"},
                {"host": "192.168.1.11", "ports": [4242], "type": "reticulum-tcp"},
                {"host": "192.168.1.50", "ports": [1234], "type": "rtl-tcp"}]
        with mock.patch.object(network, "probe_all", return_value=probe), \
                mock.patch.object(network, "scan", return_value=scan):
            res = network.net_all(self.CFG)
        by_host = {r["host"]: r for r in res}
        self.assertEqual(len(res), 3)
        # configurato vince per nome/tipo ma unisce le porte rilevate
        cfgd = by_host["192.168.1.186"]
        self.assertTrue(cfgd["configured"])
        self.assertEqual(cfgd["name"], "LoRa APRS")
        self.assertTrue(cfgd["ports"][80])            # porta 80 aggiunta dallo scan
        # i rilevati non configurati compaiono
        self.assertFalse(by_host["192.168.1.11"]["configured"])
        self.assertEqual(by_host["192.168.1.11"]["type"], "reticulum-tcp")
        self.assertEqual(by_host["192.168.1.50"]["type"], "rtl-tcp")
        # i configurati vengono prima
        self.assertTrue(res[0]["configured"])

    def test_fmt_device_e_fmt_net(self):
        rows = [{"name": "LoRa APRS", "type": "lora-aprs", "host": "192.168.1.186",
                 "ping": True, "ports": {8001: True, 80: False}, "configured": True},
                {"name": "192.168.1.50", "type": "rtl-tcp", "host": "192.168.1.50",
                 "ping": True, "ports": {1234: True}, "configured": False}]
        txt = network.fmt_net(rows)
        self.assertNotIn("*", txt)                   # niente asterischi
        self.assertIn("192.168.1.186", txt)
        self.assertIn("8001:KISS", txt)
        self.assertNotIn("80:web", txt)              # porta chiusa: non elencata
        self.assertIn("1234:SDR-rtl_tcp", txt)
        self.assertIn("[lora-aprs]", txt)
        self.assertNotIn("ping=", txt)

    def test_open_device_web(self):
        cfg = {"devices": [{"name": "ADSB", "type": "adsb", "host": "192.168.1.23",
                            "port": 30005, "web_port": 8080}]}
        with mock.patch("webbrowser.open") as wb:
            r = network.open_device_web(cfg, dtype="adsb")
        self.assertTrue(r["ok"])
        wb.assert_called_once_with("http://192.168.1.23:8080")
        self.assertFalse(network.open_device_web({"devices": []}, dtype="adsb")["ok"])

    def test_scan_rows(self):
        rows = network.scan_rows([{"host": "192.168.1.50", "ports": [1234],
                                   "type": "rtl-tcp"}])
        self.assertEqual(rows[0]["ports"], {1234: True})
        self.assertFalse(rows[0]["configured"])


class TestServices(unittest.TestCase):
    """Una riga per servizio (host con più servizi → più righe)."""

    def test_un_host_piu_servizi(self):
        net = [{"host": "192.168.1.50", "type": "unknown", "name": "192.168.1.50",
                "ports": {8000: True, 8001: True, 1234: True}, "web_port": None,
                "configured": False}]
        with mock.patch.object(network, "net_all", return_value=net):
            rows = network.services({})
        kinds = sorted(r["kind"] for r in rows)
        self.assertEqual(kinds, ["direwolf", "rtl-tcp"])
        dw = [r for r in rows if r["kind"] == "direwolf"][0]
        self.assertEqual(dw["port"], 8001)
        rt = [r for r in rows if r["kind"] == "rtl-tcp"][0]
        self.assertEqual(rt["port"], 1234)

    def test_lora_aprs_e_adsb(self):
        net = [{"host": "192.168.1.186", "type": "lora-aprs", "name": "LoRa APRS",
                "ports": {8001: True, 80: True}, "web_port": 80, "configured": True},
               {"host": "192.168.1.23", "type": "adsb", "name": "192.168.1.23",
                "ports": {30005: True, 8080: True}, "web_port": 8080, "configured": False}]
        with mock.patch.object(network, "net_all", return_value=net):
            rows = network.services({})
        by = {(r["host"], r["kind"]): r for r in rows}
        self.assertIn(("192.168.1.186", "lora-aprs"), by)
        self.assertIn(("192.168.1.23", "adsb"), by)
        self.assertEqual(by[("192.168.1.23", "adsb")]["web_port"], 8080)

    def test_label(self):
        s = {"kind": "adsb", "name": "ADSB", "host": "192.168.1.23", "port": 30005}
        self.assertEqual(network.service_label(s), "ADSB 192.168.1.23:30005")
        s2 = {"kind": "rtl-tcp", "name": "192.168.1.50", "host": "192.168.1.50", "port": 1234}
        self.assertEqual(network.service_label(s2), "RTL-TCP 192.168.1.50:1234")


class TestFeedAdsbEKiss(unittest.TestCase):
    def test_register_adsb_feed(self):
        cfg = {}
        r = network.register_adsb_feed(cfg, "192.168.1.23", 30003, 8080)
        self.assertTrue(r["ok"])
        self.assertEqual(cfg["adsb"], {"host": "192.168.1.23", "port": 30003,
                                       "protocol": "sbs", "web_port": 8080})
        self.assertEqual(network.adsb_monitor_url(cfg), "http://192.168.1.23:8080")
        # 30005 -> Beast
        network.register_adsb_feed(cfg, "192.168.1.23", 30005, 8080)
        self.assertEqual(cfg["adsb"]["protocol"], "beast")

    def test_label_adsb_tutte_le_porte(self):
        s = {"kind": "adsb", "name": "ADSB", "host": "192.168.1.23", "port": 30005,
             "ports": [30003, 30005]}
        self.assertEqual(network.service_label(s),
                         "ADSB 192.168.1.23 (30003 SBS · 30005 Beast)")

    def test_adsb_monitor_senza_host(self):
        self.assertIsNone(network.adsb_monitor_url({}))

    def test_register_lora_kiss(self):
        cfg = {"devices": []}
        r = network.register_lora_kiss(cfg, "LoRa APRS", "192.168.1.186", 8001, 80)
        self.assertTrue(r["ok"])
        self.assertEqual(cfg["devices"][0]["type"], "lora-aprs")
        self.assertEqual(cfg["devices"][0]["host"], "192.168.1.186")
        self.assertEqual(cfg["devices"][0]["port"], 8001)


class TestScanCache(unittest.TestCase):
    def setUp(self):
        network._SCAN_CACHE.update(key=None, t=0.0, data=[])

    def test_cache_evita_riscansione(self):
        calls = {"n": 0}

        def fake_scan_host(host, timeout=0.4):
            calls["n"] += 1
            return {"host": host, "ports": [8001], "type": "kiss-tnc"} if host.endswith(".5") else None

        with mock.patch.object(network, "local_subnet", return_value="192.168.1.0/29"), \
                mock.patch.object(network, "scan_host", fake_scan_host):
            r1 = network.scan()
            n1 = calls["n"]
            r2 = network.scan()                    # dalla cache
        self.assertEqual(len(r1), 1)
        self.assertEqual(r1, r2)
        self.assertEqual(calls["n"], n1)           # nessuna nuova scansione
        self.assertGreater(n1, 0)


if __name__ == "__main__":
    unittest.main()
