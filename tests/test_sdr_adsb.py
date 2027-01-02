"""Test ADS-B/sdr: protocolli readsb corretti (beast_in/sbs_in) e viewer tar1090."""
import tempfile
import unittest
from pathlib import Path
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

    def test_client_usa_connector_beast_in(self):
        """Il feed online collega il readsb locale con --net-connector ... beast_in."""
        cfg = {"adsb": {"host": "192.168.1.23", "port": 30005, "protocol": "beast"}}
        with mock.patch.object(sdr, "_adsb_exe", return_value="/usr/bin/readsb"), \
                mock.patch.object(sdr, "apply_adsb_connector",
                                  return_value={"ok": True, "detail": "ok"}) as ap:
            r = sdr.start_adsb_client(cfg)
        self.assertTrue(r["ok"])
        ap.assert_called_once_with("192.168.1.23", 30005, "beast_in")

    def test_apply_connector_scrive_net_options(self):
        import types
        sample = 'RECEIVER_OPTIONS="--device 0"\nNET_OPTIONS="--net --net-bo-port 30005"\n'
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "readsb"
            p.write_text(sample, encoding="utf-8")

            def fake_run(cmd, input=None, **kw):
                if len(cmd) >= 4 and cmd[:2] == ["sudo", "-n"] and cmd[2] == "tee":
                    Path(cmd[3]).write_bytes(input or b"")
                return types.SimpleNamespace(returncode=0)

            with mock.patch.object(sdr, "_READSB_DEFAULTS", p), \
                    mock.patch.object(sdr.subprocess, "run", side_effect=fake_run):
                r = sdr.apply_adsb_connector("192.168.1.23", 30005, "beast_in")
                self.assertTrue(r["ok"])
                self.assertTrue(r["changed"])
                txt = p.read_text(encoding="utf-8")
                self.assertIn("--net-connector 192.168.1.23,30005,beast_in", txt)
                self.assertIn("--net-bo-port 30005", txt)     # opzioni esistenti conservate
                r2 = sdr.apply_adsb_connector("192.168.1.23", 30005, "beast_in")
                self.assertFalse(r2["changed"])               # idempotente

    def test_interactive_usa_sudo_semplice(self):
        """In CLI (`interactive=True`) si usa `sudo` senza -n, così chiede la password."""
        import types
        self.assertEqual(sdr._sudo(True), ["sudo"])
        self.assertEqual(sdr._sudo(False), ["sudo", "-n"])
        seen: list[list[str]] = []
        sample = 'NET_OPTIONS="--net"\n'
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "readsb"
            p.write_text(sample, encoding="utf-8")

            def fake_run(cmd, input=None, **kw):
                seen.append(list(cmd))
                if "-n" in cmd:
                    return types.SimpleNamespace(returncode=1)     # sudo -n negato
                if "tee" in cmd:
                    Path(cmd[-1]).write_bytes(input or b"")
                return types.SimpleNamespace(returncode=0)

            with mock.patch.object(sdr, "_READSB_DEFAULTS", p), \
                    mock.patch.object(sdr.subprocess, "run", side_effect=fake_run):
                r = sdr.apply_adsb_connector("192.168.1.23", 30005, "beast_in",
                                             interactive=True)
                txt = p.read_text(encoding="utf-8")
        self.assertTrue(r["ok"])
        self.assertTrue(seen)
        self.assertTrue(all("-n" not in c for c in seen))          # nessun sudo -n
        self.assertIn("--net-connector 192.168.1.23,30005,beast_in", txt)


if __name__ == "__main__":
    unittest.main()
