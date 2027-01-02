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

    def test_service_user_dal_unit(self):
        with tempfile.TemporaryDirectory() as d:
            u = Path(d) / "readsb.service"
            u.write_text("[Service]\nUser=readsb\nExecStart=/usr/bin/readsb\n", encoding="utf-8")
            with mock.patch.object(sdr, "_READSB_UNITS", (str(u),)):
                self.assertEqual(sdr.adsb_service_user(), "readsb")
        with mock.patch.object(sdr, "_READSB_UNITS", ("/nope/x.service",)):
            self.assertEqual(sdr.adsb_service_user(), "")

    def test_perms_fix_script(self):
        """adsb-perms: regola udev plugdev + usermod readsb + reload/trigger + restart."""
        import types
        cap = {}
        with tempfile.TemporaryDirectory() as d:
            rule = Path(d) / "rtl-sdr.rules"

            def fake_run(cmd, input=None, **kw):
                cap["cmd"] = list(cmd)
                return types.SimpleNamespace(returncode=0, stderr=b"")

            with mock.patch.object(sdr, "_RTL_RULE_PATH", str(rule)), \
                    mock.patch.object(sdr, "adsb_service_user", return_value="readsb"), \
                    mock.patch.object(sdr.subprocess, "run", side_effect=fake_run), \
                    mock.patch.object(sdr, "adsb_collector_running", return_value=[1234]), \
                    mock.patch.object(sdr.time, "sleep", return_value=None):
                r = sdr.adsb_perms_fix(interactive=True)
        self.assertTrue(r["ok"])
        script = cap["cmd"][-1]
        self.assertEqual(cap["cmd"][:3], ["sudo", "bash", "-c"])     # sudo interattivo
        self.assertIn('GROUP="plugdev"', script)
        self.assertIn("usermod -aG plugdev readsb", script)
        self.assertIn("udevadm control --reload-rules", script)
        self.assertIn("udevadm trigger", script)
        self.assertIn("systemctl restart readsb", script)

    def test_perms_fix_sudo_negato(self):
        import types
        with mock.patch.object(sdr, "_RTL_RULE_PATH", "/etc/udev/rules.d/rtl-sdr.rules"), \
                mock.patch.object(sdr, "adsb_service_user", return_value="readsb"), \
                mock.patch.object(sdr.subprocess, "run",
                                  return_value=types.SimpleNamespace(
                                      returncode=1, stderr=b"sudo: password required\n")):
            r = sdr.adsb_perms_fix()
        self.assertFalse(r["ok"])
        self.assertIn("manuale", r["detail"])

    def test_apply_location_scrive_receiver_options(self):
        """`--lat/--lon` in RECEIVER_OPTIONS (PRIMA di --ppm/altre opzioni conservate)."""
        import types
        sample = ('RECEIVER_OPTIONS="--device 0 --device-type rtlsdr --gain auto --ppm 0"\n'
                  'NET_OPTIONS="--net --net-bo-port 30005"\n')
        cfg = {"identity": {"locator": "JN65CO"}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "readsb"
            p.write_text(sample, encoding="utf-8")

            def fake_run(cmd, input=None, **kw):
                if "tee" in cmd:
                    Path(cmd[-1]).write_bytes(input or b"")
                return types.SimpleNamespace(returncode=0, stderr=b"")

            with mock.patch.object(sdr, "_READSB_DEFAULTS", p), \
                    mock.patch.object(sdr.subprocess, "run", side_effect=fake_run):
                r = sdr.apply_adsb_location(cfg)
                self.assertTrue(r["ok"])
                self.assertTrue(r["changed"])
                txt = p.read_text(encoding="utf-8")
                self.assertIn("--lat 45.6042 --lon 12.2083", txt)
                self.assertIn("--device 0", txt)          # opzioni conservate
                self.assertIn("--ppm 0", txt)
                r2 = sdr.apply_adsb_location(cfg)
                self.assertFalse(r2["changed"])           # idempotente

    def test_apply_location_sostituisce_vecchie_coordinate(self):
        import types
        sample = 'RECEIVER_OPTIONS="--device 0 --lat 1.0 --lon 2.0 --gain auto"\n'
        cfg = {"identity": {"lat": 45.6042, "lon": 12.2083}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "readsb"
            p.write_text(sample, encoding="utf-8")

            def fake_run(cmd, input=None, **kw):
                if "tee" in cmd:
                    Path(cmd[-1]).write_bytes(input or b"")
                return types.SimpleNamespace(returncode=0, stderr=b"")

            with mock.patch.object(sdr, "_READSB_DEFAULTS", p), \
                    mock.patch.object(sdr.subprocess, "run", side_effect=fake_run):
                sdr.apply_adsb_location(cfg)
            txt = p.read_text(encoding="utf-8")
        self.assertNotIn("--lat 1.0", txt)
        self.assertEqual(txt.count("--lat"), 1)
        self.assertIn("--lat 45.6042 --lon 12.2083", txt)
        self.assertIn("--gain auto", txt)

    def test_apply_location_senza_coordinate(self):
        r = sdr.apply_adsb_location({"identity": {"locator": ""}})
        self.assertFalse(r["ok"])
        self.assertIn("coordinate", r["detail"].lower())

    def test_adsb_location_da_locator(self):
        ll = sdr.adsb_location({"identity": {"locator": "JN65CO"}})
        self.assertAlmostEqual(ll[0], 45.6042, places=3)
        self.assertIsNone(sdr.adsb_location({}))

    def test_adsb_local_applica_posizione(self):
        """ADS-B 1090 (pulsante) riapplica la posizione a readsb senza restart inutile."""
        cfg = {"identity": {"locator": "JN65CO"}}
        with mock.patch.object(sdr, "_adsb_exe", return_value="/usr/bin/readsb"), \
                mock.patch.object(sdr, "apply_adsb_location",
                                  return_value={"ok": True, "changed": False,
                                                "detail": "ok"}) as ap, \
                mock.patch.object(sdr, "adsb_collector_running", return_value=[1234]):
            r = sdr.start_adsb_local(cfg)
        self.assertTrue(r["ok"])
        self.assertEqual(r["url"], sdr.TAR1090_URL)
        ap.assert_called_once_with(cfg, restart_if_unchanged=False)

    def test_adsb_local_senza_coordinate_avvisa(self):
        with mock.patch.object(sdr, "_adsb_exe", return_value="/usr/bin/readsb"), \
                mock.patch.object(sdr, "apply_adsb_location",
                                  return_value={"ok": False,
                                                "detail": "coordinate mancanti"}), \
                mock.patch.object(sdr, "adsb_collector_running", return_value=[1234]):
            r = sdr.start_adsb_local({"identity": {"locator": ""}})
        self.assertTrue(r["ok"])
        self.assertIn("coordinate mancanti", r["detail"])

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
