"""Test unitari minimi del core (stdlib unittest)."""
import unittest

from packetradio.core import config as C
from packetradio.core import gen, locator, positions


class TestConfig(unittest.TestCase):
    def test_deep_merge(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        out = C.deep_merge(base, {"a": {"y": 9}, "c": 4})
        self.assertEqual(out["a"]["x"], 1)
        self.assertEqual(out["a"]["y"], 9)
        self.assertEqual(out["b"], 3)
        self.assertEqual(out["c"], 4)

    def test_call_with_ssid(self):
        self.assertEqual(C.call_with_ssid("IU3IOK", 0), "IU3IOK")
        self.assertEqual(C.call_with_ssid("IU3IOK", 12), "IU3IOK-12")
        self.assertEqual(C.call_with_ssid("iu3iok", "14"), "IU3IOK-14")

    def test_set_get(self):
        cfg = {}
        C.set_value(cfg, "packet_ip.ip", "44.61.16.2")
        self.assertEqual(C.get(cfg, "packet_ip.ip"), "44.61.16.2")


class TestGen(unittest.TestCase):
    def test_direwolf_has_mycall_and_passcode(self):
        cfg = C.deep_merge(C.DEFAULTS, {
            "identity": {"callsign": "IU3IOK", "callsign_aprs": "IU3IOK-12",
                         "aprs_passcode": "18101"},
            "audio": {"device": "plughw:2,0"},
        })
        txt = gen.render_direwolf(cfg)
        self.assertIn("MYCALL  IU3IOK-12", txt)
        self.assertIn("IGLOGIN   IU3IOK 18101", txt)
        self.assertIn("ADEVICE  plughw:2,0", txt)

    def test_no_iglogin_without_passcode(self):
        cfg = C.deep_merge(C.DEFAULTS, {"identity": {"callsign": "IU3IOK", "aprs_passcode": ""}})
        txt = gen.render_direwolf(cfg)
        self.assertNotIn("IGLOGIN   ", txt)

    def test_pat_mycall_ssid(self):
        cfg = C.deep_merge(C.DEFAULTS, {"identity": {"callsign": "IU3IOK"},
                                        "winlink": {"ssid": 10}})
        self.assertEqual(gen.render_pat(cfg)["mycall"], "IU3IOK-10")


class TestLocator(unittest.TestCase):
    def test_maidenhead_jn65co(self):
        lat, lon = locator.maidenhead_to_latlon("JN65CO")
        self.assertAlmostEqual(lat, 45.6042, places=3)
        self.assertAlmostEqual(lon, 12.2083, places=3)

    def test_maidenhead_4_chars_and_invalid(self):
        lat, lon = locator.maidenhead_to_latlon("JN65")
        self.assertAlmostEqual(lat, 45.5, places=3)
        self.assertAlmostEqual(lon, 13.0, places=3)
        self.assertIsNone(locator.maidenhead_to_latlon(""))
        self.assertIsNone(locator.maidenhead_to_latlon("ZZ"))
        self.assertIsNone(locator.maidenhead_to_latlon("JNxx"))

    def test_latlon_to_maidenhead(self):
        self.assertEqual(locator.latlon_to_maidenhead(45.6042, 12.2083), "JN65CO")
        self.assertEqual(locator.latlon_to_maidenhead(41.7148, -72.7273), "FN31PR")
        self.assertEqual(locator.latlon_to_maidenhead(45.6042, 12.2083, 8), "JN65CO45")

    def test_distance_and_bearing(self):
        km = locator.distance_km(41.9028, 12.4964, 45.4642, 9.19)   # Roma -> Milano
        self.assertAlmostEqual(km, 477.0, delta=2.0)
        brg = locator.bearing_deg(41.9028, 12.4964, 45.4642, 9.19)
        self.assertAlmostEqual(brg, 327.0, delta=2.0)
        self.assertEqual(locator.cardinal(brg), "NNW")
        self.assertEqual(locator.distance_km(45.0, 12.0, 45.0, 12.0), 0.0)
        self.assertEqual(locator.cardinal(0), "N")
        self.assertEqual(locator.cardinal(90), "E")

    def test_rel_and_origin(self):
        cfg = C.deep_merge(C.DEFAULTS, {"identity": {"locator": "JN65CO"}})
        home = locator.origin(cfg)
        self.assertIsNotNone(home)
        r = locator.rel(home, 45.605, 12.243)
        self.assertAlmostEqual(r["km"], 2.7, places=1)
        self.assertEqual(r["card"], "E")
        self.assertIn("km", locator.fmt_rel(r))
        self.assertEqual(locator.rel(None, 45.0, 12.0), {})
        self.assertEqual(locator.fmt_rel({}), "")
        self.assertIsNone(locator.origin({"identity": {"locator": ""}}))

    def test_sort_by_distance(self):
        st = {"FAR": {"call": "FAR", "lat": 45.4642, "lon": 9.19},
              "NEAR": {"call": "NEAR", "lat": 45.605, "lon": 12.243}}
        home = (45.6042, 12.2083)
        self.assertEqual([s["call"] for s in locator.sort_by_distance(st, home)],
                         ["NEAR", "FAR"])


class TestPositions(unittest.TestCase):
    def test_parse_aprs_payload(self):
        pos = positions.parse_aprs_payload("!4536.30N/01214.58E&comment")
        self.assertIsNotNone(pos)
        self.assertAlmostEqual(pos[0], 45.605, places=2)
        self.assertAlmostEqual(pos[1], 12.243, places=2)


if __name__ == "__main__":
    unittest.main()
