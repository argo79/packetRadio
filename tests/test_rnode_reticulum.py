"""Test RNode (Bluetooth) e parametri RNodeInterface letti da ~/.reticulum/config."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from packetradio.core import reticulum, rnode


RETICULUM_CFG = """
  [[RNode LoRa Interface]]
    type = RNodeInterface
    enabled = no
    port = tcp://192.168.1.184
    frequency = 869000000
    bandwidth = 250000
    txpower = 27
    spreadingfactor = 8
    codingrate = 5
    airtime_limit_long = 1

  [[Direwolf KISS]]
    type = AX25KISSInterface
    frequency = 144950000
"""


class TestRnodeParams(unittest.TestCase):
    def test_parse_reticulum_config(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config"
            p.write_text(RETICULUM_CFG, encoding="utf-8")
            r = reticulum.rnode_params(p)
        self.assertTrue(r["found"])
        self.assertEqual(r["frequency"], "869000000")
        self.assertEqual(r["bandwidth"], "250000")
        self.assertEqual(r["txpower"], "27")
        self.assertEqual(r["spreadingfactor"], "8")
        self.assertEqual(r["codingrate"], "5")
        self.assertEqual(r["port"], "tcp://192.168.1.184")
        self.assertEqual(r["enabled"], "no")

    def test_file_assente(self):
        r = reticulum.rnode_params("/nonexistent/reticulum/config")
        self.assertFalse(r["found"])
        self.assertEqual(r["frequency"], "")


class TestRnodeBt(unittest.TestCase):
    def test_flag_bluetooth(self):
        calls = []
        with mock.patch.object(rnode, "resolve_port", side_effect=lambda p: p), \
                mock.patch.object(rnode, "_run",
                                  side_effect=lambda a, **k: calls.append(a) or
                                  {"ok": True, "detail": "ok"}), \
                mock.patch.object(rnode, "leave", return_value={"ok": True, "detail": ""}):
            r = rnode.bt_on("/dev/ttyACM0")
            rnode.bt_off("/dev/ttyACM0")
            rnode.bt_pair("/dev/ttyACM0")
        self.assertIn("123456", r["detail"])
        self.assertEqual([c[0] for c in calls], ["-b", "-B", "-p"])
        self.assertTrue(all(c[-1] == "/dev/ttyACM0" for c in calls))


RNS_SAMPLE = """
[reticulum]
  enable_transport = no

[interfaces]
  [[RNode LoRa Interface]]
    type = RNodeInterface
    enabled = no
    port = tcp://10.0.0.1
    frequency = 869000000
"""


class TestReticulumInterfaces(unittest.TestCase):
    def _write(self, tmp):
        p = Path(tmp) / "config"
        p.write_text(RNS_SAMPLE, encoding="utf-8")
        return p

    def test_add_tcp_interface(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._write(d)
            with mock.patch.object(reticulum, "_reticulum_cfg_path", return_value=p):
                r = reticulum.add_tcp_interface({}, "192.168.1.11", 4242)
            self.assertTrue(r["ok"])
            self.assertTrue(r["changed"])
            txt = p.read_text(encoding="utf-8")
            self.assertIn("type = TCPClientInterface", txt)
            self.assertIn("target_host = 192.168.1.11", txt)
            self.assertIn("target_port = 4242", txt)
            with mock.patch.object(reticulum, "_reticulum_cfg_path", return_value=p):
                r2 = reticulum.add_tcp_interface({}, "192.168.1.11", 4242)
            self.assertFalse(r2["changed"])            # idempotente

    def test_set_rnode_tcp(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._write(d)
            with mock.patch.object(reticulum, "_reticulum_cfg_path", return_value=p):
                r = reticulum.set_rnode_tcp({}, "192.168.1.184", 7633)
            self.assertTrue(r["ok"])
            txt = p.read_text(encoding="utf-8")
            self.assertIn("port = tcp://192.168.1.184", txt)
            self.assertNotIn("tcp://10.0.0.1", txt)


if __name__ == "__main__":
    unittest.main()
