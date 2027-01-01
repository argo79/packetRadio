"""Test di core/fldigi.py contro un finto server XML-RPC locale (nessuna fldigi reale)."""
import socket
import threading
import unittest
from xmlrpc.server import SimpleXMLRPCServer

from packetradio.core import fldigi

STATE = {"mode": "PSK31", "freq": 14070000}


def _start_fake_fldigi():
    srv = SimpleXMLRPCServer(("127.0.0.1", 0), logRequests=False, allow_none=True)
    srv.register_function(lambda: STATE["mode"], "fldigi.get_mode")
    srv.register_function(lambda: STATE["freq"], "fldigi.get_frequency")

    def set_mode(mode):
        STATE["mode"] = str(mode).upper()
        return ""

    def set_freq(hz):
        STATE["freq"] = int(hz)
        return ""

    srv.register_function(set_mode, "fldigi.set_mode")
    srv.register_function(set_freq, "fldigi.set_frequency")
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


class TestFldigiRpc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        STATE.update(mode="PSK31", freq=14070000)
        cls.srv = _start_fake_fldigi()
        cls.cfg = {"fldigi": {"rpc_host": "127.0.0.1",
                             "rpc_port": cls.srv.server_address[1]}}

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        STATE.update(mode="PSK31", freq=14070000)   # ogni test parte dallo stato iniziale

    def test_status(self):
        res = fldigi.status(self.cfg)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "PSK31")
        self.assertEqual(res["freq"], 14070000)
        self.assertIn("14.0700 MHz", res["detail"])

    def test_set_mode_and_freq(self):
        self.assertTrue(fldigi.set_mode(self.cfg, "rtty")["ok"])
        self.assertEqual(STATE["mode"], "RTTY")
        self.assertTrue(fldigi.set_freq(self.cfg, 7074000)["ok"])
        self.assertEqual(STATE["freq"], 7074000)
        st = fldigi.status(self.cfg)
        self.assertEqual((st["mode"], st["freq"]), ("RTTY", 7074000))
        self.assertFalse(fldigi.set_mode(self.cfg, "  ")["ok"])
        self.assertFalse(fldigi.set_freq(self.cfg, 0)["ok"])

    def test_parse_freq(self):
        self.assertEqual(fldigi.parse_freq("14074000"), 14074000)
        self.assertEqual(fldigi.parse_freq("7.074"), 7074000)
        self.assertEqual(fldigi.parse_freq("7074k"), 7074000)
        self.assertEqual(fldigi.parse_freq("7.074 MHz"), 7074000)
        self.assertEqual(fldigi.parse_freq("14.074m"), 14074000)
        self.assertIsNone(fldigi.parse_freq(""))
        self.assertIsNone(fldigi.parse_freq("abc"))
        self.assertIsNone(fldigi.parse_freq("0"))

    def test_rpc_addr_defaults(self):
        self.assertEqual(fldigi.rpc_addr({}), (fldigi.DEFAULT_HOST, fldigi.DEFAULT_PORT))
        self.assertEqual(fldigi.rpc_addr({"fldigi": {"rpc_port": "nope"}}),
                         (fldigi.DEFAULT_HOST, fldigi.DEFAULT_PORT))
        self.assertEqual(fldigi.rpc_addr({"fldigi": {"rpc_host": "10.0.0.2",
                                                     "rpc_port": 9000}}),
                         ("10.0.0.2", 9000))


class TestFldigiOffline(unittest.TestCase):
    def test_server_assente(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()   # porta libera: nessun server in ascolto
        res = fldigi.status({"fldigi": {"rpc_port": port}})
        self.assertFalse(res["ok"])
        self.assertIn("non raggiungibile", res["detail"])
        self.assertFalse(fldigi.set_mode({"fldigi": {"rpc_port": port}}, "PSK31")["ok"])
        self.assertFalse(fldigi.set_freq({"fldigi": {"rpc_port": port}}, 7074000)["ok"])


if __name__ == "__main__":
    unittest.main()
