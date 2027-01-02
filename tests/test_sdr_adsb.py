"""Test ADS-B/sdr: protocolli readsb corretti (beast_in/sbs_in) e viewer tar1090."""
import unittest
from unittest import mock

from packetradio.core import sdr


class TestAdsbProto(unittest.TestCase):
    def test_protocollo_beast_sbs(self):
        # `_in` = RICEVI dal feed remoto (era sbagliato `_out` -> 0 messaggi)
        self.assertEqual(sdr._adsb_proto(30005), "beast_in")
        self.assertEqual(sdr._adsb_proto(30003), "sbs_in")
        self.assertEqual(sdr._adsb_proto(1234, "beast"), "beast_in")

    def test_viewer_tar1090(self):
        self.assertEqual(sdr.TAR1090_URL, "http://localhost/tar1090")

    def test_client_senza_feed(self):
        r = sdr.start_adsb_client({})
        self.assertFalse(r["ok"])
        self.assertIn("nessun feed", r["detail"].lower())

    def test_client_flag_validi(self):
        """readsb: --net-connector con beast_in, NIENTE --net-web-port."""
        cfg = {"adsb": {"host": "192.168.1.23", "port": 30005, "protocol": "beast"}}
        cap = {}

        class P:
            pid = 999999

            def poll(self):
                return 1          # termina subito (fail) ma il comando è catturato

        def fake_popen(cmd, **kw):
            cap["cmd"] = list(cmd)
            return P()

        with mock.patch.object(sdr, "_adsb_exe", return_value="/usr/bin/readsb"), \
                mock.patch.object(sdr, "adsb_remote_running", return_value=[]), \
                mock.patch.object(sdr.subprocess, "Popen", side_effect=fake_popen), \
                mock.patch.object(sdr.time, "sleep", return_value=None):
            sdr.start_adsb_client(cfg)
        cmd = cap["cmd"]
        self.assertIn("--net-connector", cmd)
        self.assertIn("192.168.1.23,30005,beast_in", ",".join(cmd))
        self.assertNotIn("--net-web-port", cmd)


if __name__ == "__main__":
    unittest.main()
