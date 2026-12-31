"""Test unitari minimi del core (stdlib unittest)."""
import unittest

from packetradio.core import config as C
from packetradio.core import gen, positions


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


class TestPositions(unittest.TestCase):
    def test_parse_aprs_payload(self):
        pos = positions.parse_aprs_payload("!4536.30N/01214.58E&comment")
        self.assertIsNotNone(pos)
        self.assertAlmostEqual(pos[0], 45.605, places=2)
        self.assertAlmostEqual(pos[1], 12.243, places=2)


if __name__ == "__main__":
    unittest.main()
