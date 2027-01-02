"""CLI `adsb-connector`: collegamento del readsb locale al feed ADS-B remoto."""
import contextlib
import io
import types
import unittest
from unittest import mock

from packetradio import cli
from packetradio.core import sdr


def _quiet(fn, *a, **kw):
    """Esegue `fn` azzerando l'output su stdout."""
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


class TestAdsbConnectorCli(unittest.TestCase):
    def test_parser_accetta_host_porta_proto(self):
        args = cli.build_parser().parse_args(["adsb-connector", "10.0.0.5", "30003",
                                              "--proto", "sbs_in"])
        self.assertEqual(args.cmd, "adsb-connector")
        self.assertEqual(args.host, "10.0.0.5")
        self.assertEqual(args.port, 30003)
        self.assertEqual(args.proto, "sbs_in")

    def test_senza_feed_esce_2(self):
        args = types.SimpleNamespace(host=None, port=None, proto=None)
        rc = _quiet(cli.cmd_adsb_connector, args, {})
        self.assertEqual(rc, 2)

    def test_feed_da_config_interattivo(self):
        args = types.SimpleNamespace(host=None, port=None, proto=None)
        cfg = {"adsb": {"host": "192.168.1.23", "port": 30005, "protocol": "beast"}}
        with mock.patch.object(sdr, "apply_adsb_connector",
                              return_value={"ok": True, "detail": "ok"}) as ap:
            rc = _quiet(cli.cmd_adsb_connector, args, cfg)
        self.assertEqual(rc, 0)
        ap.assert_called_once_with("192.168.1.23", 30005, "beast_in", interactive=True)

    def test_fallimento_esce_1(self):
        args = types.SimpleNamespace(host="10.0.0.5", port=30003, proto=None)
        with mock.patch.object(sdr, "apply_adsb_connector",
                              return_value={"ok": False, "detail": "serve sudo"}) as ap:
            rc = _quiet(cli.cmd_adsb_connector, args, {})
        self.assertEqual(rc, 1)
        ap.assert_called_once_with("10.0.0.5", 30003, "sbs_in", interactive=True)


if __name__ == "__main__":
    unittest.main()


class TestAdsbLocCli(unittest.TestCase):
    def test_parser_adsb_loc(self):
        args = cli.build_parser().parse_args(["adsb-loc"])
        self.assertEqual(args.cmd, "adsb-loc")

    def test_chiama_apply_interattivo(self):
        cfg = {"identity": {"locator": "JN65CO"}}
        with mock.patch.object(sdr, "apply_adsb_location",
                              return_value={"ok": True, "detail": "ok"}) as ap:
            rc = _quiet(cli.cmd_adsb_loc, types.SimpleNamespace(), cfg)
        self.assertEqual(rc, 0)
        ap.assert_called_once_with(cfg, interactive=True)

    def test_fallimento_esce_1(self):
        with mock.patch.object(sdr, "apply_adsb_location",
                              return_value={"ok": False, "detail": "coordinate mancanti"}):
            rc = _quiet(cli.cmd_adsb_loc, types.SimpleNamespace(), {})
        self.assertEqual(rc, 1)


class TestAdsbPermsCli(unittest.TestCase):
    def test_parser_adsb_perms(self):
        args = cli.build_parser().parse_args(["adsb-perms"])
        self.assertEqual(args.cmd, "adsb-perms")

    def test_chiama_fix_interattivo(self):
        with mock.patch.object(sdr, "adsb_perms_fix",
                              return_value={"ok": True, "detail": "ok"}) as ap:
            rc = _quiet(cli.cmd_adsb_perms, types.SimpleNamespace(), {})
        self.assertEqual(rc, 0)
        ap.assert_called_once_with(interactive=True)

    def test_fallimento_esce_1(self):
        with mock.patch.object(sdr, "adsb_perms_fix",
                              return_value={"ok": False, "detail": "serve sudo"}):
            rc = _quiet(cli.cmd_adsb_perms, types.SimpleNamespace(), {})
        self.assertEqual(rc, 1)